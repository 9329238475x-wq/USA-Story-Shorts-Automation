"""
Satisfying Background Clip Harvester (Full YouTube Clips @ 1.90x Speed — 0 API Clips)
====================================================================================
- Uses ONLY YouTube videos from channels/satisfying_channels.json (0 Pexels/Pixabay API clips).
- Filters strictly for source clips with duration >= 5.0s (preferring >= 30s, <= 185s).
- Uses the FULL YouTube clip sped up to 1.90x (setpts=PTS/1.90) + mirror + color grade + vignette + unsharp, 1080x1920@30fps muted.
- Tracks channels/clip_history.json so background clips do not repeat across videos or layers.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import re
import shutil
import socket
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from config import (
    ALLOW_API_CLIPS,
    BASE_DIR,
    CLIP_HISTORY_FILE,
    CLIP_SPEED,
    FPS,
    MAX_SOURCE_CLIP_SEC,
    MIN_SOURCE_CLIP_SEC,
    OUT_H,
    OUT_W,
    PREFERRED_CLIP_SEC,
    SATISFYING_CHANNELS_FILE,
    TOKEN_FILE,
)


def load_satisfying_channels(approved_only: bool = True) -> List[Dict[str, Any]]:
    if not SATISFYING_CHANNELS_FILE.exists():
        return []
    entries = json.loads(SATISFYING_CHANNELS_FILE.read_text(encoding="utf-8"))
    if approved_only:
        return [c for c in entries if bool(c.get("approved", True))]
    return entries


def load_clip_history() -> Dict[str, Any]:
    if CLIP_HISTORY_FILE.exists():
        data = json.loads(CLIP_HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("used_clip_ids", [])
            return data
    return {"used_clip_ids": []}


def save_clip_history(history: Dict[str, Any]) -> None:
    CLIP_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    history["used_clip_ids"] = list(history.get("used_clip_ids", []))[-600:]
    CLIP_HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _probe_duration(path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True, text=True, check=False,
    )
    try:
        return float((proc.stdout or "0").strip() or "0")
    except ValueError:
        return 0.0


def _parse_iso_duration(iso_str: str) -> float:
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$", str(iso_str or ""))
    if not m:
        return 0.0
    h = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    s = float(m.group(3) or 0.0)
    return h * 3600.0 + mins * 60.0 + s


def _ytdlp_env_args() -> List[str]:
    """Attach WARP/SOCKS proxy, bgutil PO-Token, fresh cookies, and JS runtime args."""
    args: List[str] = []
    proxy = (os.environ.get("WARP_SOCKS_PROXY") or os.environ.get("YTDLP_PROXY") or "").strip()
    if proxy:
        args.extend(["--proxy", proxy])
    # Fresh Netscape cookies from GitHub Actions secret YT_COOKIES_TXT
    env_ck = os.environ.get("YT_COOKIES_TXT", "").strip()
    if env_ck and len(env_ck) > 100:
        ck_path = Path("/tmp/usa_yt_cookies.txt")
        if not ck_path.exists() or ck_path.stat().st_size < 100:
            ck_path.write_text(env_ck + "\n", encoding="utf-8")
        args.extend(["--cookies", str(ck_path)])
    # Optional local bgutil PO-Token server on 127.0.0.1:4416
    try:
        with socket.create_connection(("127.0.0.1", 4416), timeout=0.5):
            args.extend(["--extractor-args", "youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416"])
    except OSError:
        pass
    deno = shutil.which("deno")
    node = shutil.which("node")
    if deno:
        args.extend(["--js-runtimes", f"deno:{deno}"])
    elif node:
        args.extend(["--js-runtimes", f"node:{node}"])
    return args


def _list_channel_shorts_ytdlp(
    shorts_url: str,
    max_items: int = 50,
    min_sec: float = MIN_SOURCE_CLIP_SEC,
    max_sec: float = MAX_SOURCE_CLIP_SEC,
) -> List[Dict[str, Any]]:
    cmd = [
        sys.executable, "-m", "yt_dlp", "--no-update",
        *_ytdlp_env_args(),
        "--flat-playlist", "--playlist-end", str(max_items),
        "--dump-json", shorts_url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out: List[Dict[str, Any]] = []
    if proc.returncode != 0:
        return out
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid = str(obj.get("id") or "").strip()
        if not vid:
            continue
        dur = float(obj.get("duration") or 0.0)
        if dur > 0 and (dur < min_sec or dur > max_sec):
            continue
        out.append({
            "id": vid,
            "url": f"https://www.youtube.com/shorts/{vid}",
            "title": str(obj.get("title") or "").strip(),
            "duration": dur,
        })
    return out


def _list_channel_shorts_yt_api(
    uploads_pid: str,
    max_items: int = 50,
    min_sec: float = MIN_SOURCE_CLIP_SEC,
    max_sec: float = MAX_SOURCE_CLIP_SEC,
) -> List[Dict[str, Any]]:
    """Fast YouTube Data API lookup filtering strictly for 30s-185s videos."""
    if not uploads_pid:
        return []
    api_key = os.environ.get("YT_API_KEY", "").strip()
    vids: List[str] = []

    if api_key:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"part": "contentDetails", "playlistId": uploads_pid, "maxResults": min(50, max_items), "key": api_key},
            timeout=15,
        )
        if resp.status_code == 200:
            vids = [
                it["contentDetails"]["videoId"]
                for it in (resp.json().get("items") or [])
                if (it.get("contentDetails") or {}).get("videoId")
            ]
        if vids:
            vresp = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "contentDetails,snippet", "id": ",".join(vids[:50]), "key": api_key},
                timeout=15,
            )
            if vresp.status_code == 200:
                valid: List[Dict[str, Any]] = []
                for vi in (vresp.json().get("items") or []):
                    d = _parse_iso_duration(vi["contentDetails"].get("duration", ""))
                    if min_sec <= d <= max_sec:
                        valid.append({
                            "id": vi["id"],
                            "url": f"https://www.youtube.com/shorts/{vi['id']}",
                            "title": (vi.get("snippet") or {}).get("title", ""),
                            "duration": d,
                        })
                return valid

    tok_env = os.environ.get("YOUTUBE_TOKEN_JSON", "").strip()
    tok = TOKEN_FILE if TOKEN_FILE.exists() else (BASE_DIR.parent / "token.json")
    if tok_env or tok.exists():
        try:
            from google.auth.transport.requests import Request as GoogleAuthRequest
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build

            if tok_env:
                creds = Credentials.from_authorized_user_info(json.loads(tok_env))
            else:
                creds = Credentials.from_authorized_user_file(
                    str(tok), ["https://www.googleapis.com/auth/youtube.readonly"]
                )
            if creds.expired and creds.refresh_token:
                creds.refresh(GoogleAuthRequest())
            yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
            pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads_pid, maxResults=min(50, max_items)).execute()
            vids = [x["contentDetails"]["videoId"] for x in pl.get("items", []) if (x.get("contentDetails") or {}).get("videoId")]
            if not vids:
                return []
            vr = yt.videos().list(part="contentDetails,snippet", id=",".join(vids[:50])).execute()
            valid = []
            for vi in vr.get("items", []):
                d = _parse_iso_duration(vi["contentDetails"].get("duration", ""))
                if min_sec <= d <= max_sec:
                    valid.append({
                        "id": vi["id"],
                        "url": f"https://www.youtube.com/shorts/{vi['id']}",
                        "title": (vi.get("snippet") or {}).get("title", ""),
                        "duration": d,
                    })
            return valid
        except Exception:
            return []
    return []


def _normalize_full_clip_speed(
    src_mp4: Path,
    out_mp4: Path,
    min_source_sec: float = MIN_SOURCE_CLIP_SEC,
    max_source_sec: float = MAX_SOURCE_CLIP_SEC,
    speed: float = CLIP_SPEED,
) -> float:
    """
    Speed up full YT clip to 1.90x (VIDEO ONLY), mirror (hflip), apply cinematic
    color grading + subtle vignette & crispness, strip audio, scale to 1080x1920@30fps.
    """
    src_dur = _probe_duration(src_mp4)
    if src_dur < min_source_sec or src_dur > max_source_sec + 5.0:
        return 0.0

    # 1.90x speed + horizontal mirror + rich cinematic storytelling color grade + sharpness + vignette
    vf = (
        f"setpts=PTS/{speed:.4f},"
        f"hflip,"
        f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
        f"crop={OUT_W}:{OUT_H},fps={FPS},"
        f"eq=contrast=1.09:saturation=1.18:brightness=-0.02:gamma=0.97,"
        f"colorbalance=rs=0.03:gs=-0.01:bs=-0.03:rm=0.02:bm=-0.02,"
        f"unsharp=5:5:0.45:5:5:0.0,"
        f"vignette=PI/4.5,"
        f"setsar=1"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(src_mp4),
        "-an",
        "-vf", vf,
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size < 80_000:
        out_mp4.unlink(missing_ok=True)
        return 0.0

    out_dur = _probe_duration(out_mp4)
    if out_dur < max(2.5, (min_source_sec / speed) * 0.80):
        out_mp4.unlink(missing_ok=True)
        return 0.0
    return out_dur


def _rotate_warp_proxy_usa() -> str:
    """Regenerates a fresh Cloudflare WARP WireProxy egress IP when YouTube bot-guard blocks clips."""
    try:
        wd = Path("/tmp/warp_bin")
        wg, wp = wd / "wgcf", wd / "wireproxy"
        if not (wg.exists() and wp.exists()):
            return os.environ.get("WARP_SOCKS_PROXY", "").strip()
        subprocess.run(["pkill", "-f", "wireproxy"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        for fn in ("wgcf-account.toml", "wgcf-profile.conf", "wp.conf"):
            (wd / fn).unlink(missing_ok=True)
        subprocess.run([str(wg), "register", "--accept-tos"], cwd=str(wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        subprocess.run([str(wg), "generate"], cwd=str(wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        wc = wd / "wp.conf"
        wc.write_text((wd / "wgcf-profile.conf").read_text(encoding="utf-8") + "\n[Socks5]\nBindAddress = 127.0.0.1:1080\n", encoding="utf-8")
        subprocess.Popen([str(wp), "-c", str(wc)], cwd=str(wd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(15):
            try:
                with socket.create_connection(("127.0.0.1", 1080), timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        os.environ["WARP_SOCKS_PROXY"] = "socks5://127.0.0.1:1080"
        print("🔄 Rotated Cloudflare WARP IP for USA clip harvester.", flush=True)
        return os.environ["WARP_SOCKS_PROXY"]
    except Exception as exc:
        print(f"⚠️ USA WARP rotate note: {str(exc)[:100]}", flush=True)
        return os.environ.get("WARP_SOCKS_PROXY", "").strip()


def _download_and_render_full_yt_clip(
    video_url: str,
    out_mp4: Path,
    min_source_sec: float = MIN_SOURCE_CLIP_SEC,
    max_source_sec: float = MAX_SOURCE_CLIP_SEC,
    speed: float = CLIP_SPEED,
) -> float:
    raw_mp4 = out_mp4.with_name(out_mp4.stem + "_raw.mp4")
    try:
        dl = subprocess.run(
            [
                sys.executable, "-m", "yt_dlp", "--no-update",
                *_ytdlp_env_args(),
                "-f", "bestvideo[height<=1920][width<=1920][ext=mp4]/bestvideo[height<=1920][width<=1920]/best[ext=mp4]/best",
                "--merge-output-format", "mp4",
                "--socket-timeout", "20",
                "--retries", "3",
                "-o", str(raw_mp4),
                video_url,
            ],
            capture_output=True, text=True, check=False,
        )
        if dl.returncode != 0 or not raw_mp4.exists():
            err_tail = ((dl.stderr or "").strip().splitlines() or [""])[-1][:140]
            if err_tail:
                print(f"⚠️ YT clip dl fail [{video_url[-11:]}]: {err_tail}", flush=True)
            return 0.0
        return _normalize_full_clip_speed(
            raw_mp4,
            out_mp4,
            min_source_sec=min_source_sec,
            max_source_sec=max_source_sec,
            speed=speed,
        )
    finally:
        raw_mp4.unlink(missing_ok=True)


def harvest_youtube_clips(
    total_duration_sec: float,
    work_dir: Path,
    min_source_sec: float = MIN_SOURCE_CLIP_SEC,
    speed: float = CLIP_SPEED,
    max_workers: int = 4,
    exclude_clip_ids: Optional[set[str]] = None,
) -> List[Tuple[Path, float, str]]:
    """
    Strictly YouTube-only (0 API clips from Pexels/Pixabay):
    Downloads FULL satisfying YouTube videos across active channels, speeds each to 1.90x
    (mirrored + color graded + vignette), and excludes clips already used across layers.
    """
    if ALLOW_API_CLIPS:
        raise RuntimeError("ALLOW_API_CLIPS must stay False per user rule (YouTube-only clips).")

    work_dir = Path(work_dir)
    clips_dir = work_dir / "clips_full_190x"
    clips_dir.mkdir(parents=True, exist_ok=True)

    channels = load_satisfying_channels(approved_only=True)
    if not channels:
        raise RuntimeError(f"No approved channels found in {SATISFYING_CHANNELS_FILE}")

    history = load_clip_history()
    used_ids: set[str] = set(history.get("used_clip_ids", []))
    if exclude_clip_ids:
        used_ids.update(exclude_clip_ids)
    random.shuffle(channels)

    per_ch_pools: List[List[Tuple[str, Dict[str, Any]]]] = []
    print(f"Scanning {len(channels)} active YT channels for FULL >= {min_source_sec:.0f}s videos (at {speed:.2f}x speed, 0 API clips)...", flush=True)

    def _scan_one(ch: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
        items = _list_channel_shorts_yt_api(
            ch.get("uploads_playlist_id", ""),
            max_items=50,
            min_sec=min_source_sec,
            max_sec=MAX_SOURCE_CLIP_SEC,
        )
        if not items:
            items = _list_channel_shorts_ytdlp(
                ch["shorts_url"],
                max_items=40,
                min_sec=min_source_sec,
                max_sec=MAX_SOURCE_CLIP_SEC,
            )
        fresh = [it for it in items if it["id"] not in used_ids]
        random.shuffle(fresh)
        return [(ch["handle"], it) for it in fresh]

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(_scan_one, ch) for ch in channels]
        for fut in as_completed(futs):
            try:
                res = fut.result()
                if res:
                    per_ch_pools.append(res)
            except Exception:
                pass

    # Prefer >= 30s full clips first (fewer total cuts), then < 30s full clips if needed, interleaved across channels
    queue: List[Tuple[str, Dict[str, Any]]] = []
    long_pools = [[it for it in pool if (it[1].get("duration") or 0) >= PREFERRED_CLIP_SEC] for pool in per_ch_pools]
    short_pools = [[it for it in pool if 0 < (it[1].get("duration") or 0) < PREFERRED_CLIP_SEC] for pool in per_ch_pools]
    unknown_pools = [[it for it in pool if not it[1].get("duration")] for pool in per_ch_pools]

    for tier_pools in (long_pools, short_pools, unknown_pools):
        r_idx = 0
        while len(queue) < 60:
            added = False
            for pool in tier_pools:
                if r_idx < len(pool):
                    queue.append(pool[r_idx])
                    added = True
            if not added:
                break
            r_idx += 1

    print(f"Found {len(queue)} eligible >= {min_source_sec:.0f}s YT videos across {len(per_ch_pools)} channels.", flush=True)
    if not queue:
        raise RuntimeError(f"No >= {min_source_sec:.0f}s YouTube videos found across channels.")

    chosen: List[Tuple[Path, float, str]] = []
    covered_sec = 0.0
    idx = 0

    # Download in small parallel waves (~4 clips at a time) until covered_sec >= total_duration_sec
    while covered_sec < total_duration_sec and idx < len(queue):
        est_remaining_clips = max(1, min(5, int((total_duration_sec - covered_sec) / (min_source_sec / speed)) + 1))
        wave = queue[idx : idx + max(2, est_remaining_clips)]
        idx += len(wave)

        wave_results: List[Tuple[int, Path, float, str, str]] = []
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            fut_map = {}
            for offset, (handle, cand) in enumerate(wave):
                if cand["id"] in used_ids:
                    continue
                out_mp4 = clips_dir / f"ytclip_{idx - len(wave) + offset:02d}_{cand['id']}.mp4"
                fut = ex.submit(
                    _download_and_render_full_yt_clip,
                    cand["url"],
                    out_mp4,
                    min_source_sec,
                    MAX_SOURCE_CLIP_SEC,
                    speed,
                )
                fut_map[fut] = (offset, handle, cand["id"], out_mp4)

            for fut in as_completed(fut_map):
                offset, handle, vid, out_mp4 = fut_map[fut]
                try:
                    out_dur = float(fut.result() or 0.0)
                    if out_dur > 0.0:
                        wave_results.append((offset, out_mp4, out_dur, vid, handle))
                except Exception:
                    pass

        wave_results.sort(key=lambda x: x[0])
        if not wave_results:
            _rotate_warp_proxy_usa()
            time.sleep(4)
        for _, path, out_dur, vid, handle in wave_results:
            if covered_sec >= total_duration_sec:
                path.unlink(missing_ok=True)
                continue
            chosen.append((path, out_dur, vid))
            used_ids.add(vid)
            covered_sec += out_dur
            print(f"  + Full YT clip [{handle}] {vid} -> {out_dur:.1f}s @ {speed:.2f}x (total={covered_sec:.1f}/{total_duration_sec:.1f}s)", flush=True)

    if covered_sec < total_duration_sec:
        raise RuntimeError(f"Only collected {covered_sec:.1f}s of >= {min_source_sec:.0f}s YT clips (needed {total_duration_sec:.1f}s).")

    history["used_clip_ids"] = [*history.get("used_clip_ids", []), *[vid for _, _, vid in chosen]]
    save_clip_history(history)
    print(f"✓ Harvested {len(chosen)} FULL YouTube clips ({covered_sec:.1f}s @ {speed:.2f}x, 0 API clips).", flush=True)
    return chosen
