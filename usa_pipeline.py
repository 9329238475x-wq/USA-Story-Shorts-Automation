"""
Dual-Layer Story Shorts Orchestrator (1 Run -> 4 Distinct Videos: 2 Hindi India + 2 English USA)
===============================================================================================
- Layer 1 (Hindi, India Prime Time: 12:30 PM & 08:00 PM IST):
    Uses YOUTUBE_TOKEN_HI_JSON (fallback YOUTUBE_TOKEN_JSON -> Colony X 3D!).
- Layer 2 (English, USA Prime Time: 09:00 AM & 06:00 PM ET):
    Uses YOUTUBE_TOKEN_EN_JSON (gracefully skips if not yet connected!).
- Self-Learning: inspects EACH channel's top winners (views + engagement) before writing stories!
- Visuals: 1.90x video clips ONLY (Piper male voice untouched), mirror + color grade + vignette + xfade transitions!
- Strict Anti-Repeat: ZERO shared stories or video clips across all 4 videos in one run!
- Strict Tag Rule: YouTube snippet.tags ALWAYS [] — hashtags live inside description only!
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from clip_harvester import harvest_youtube_clips
from config import (
    ALLOW_API_CLIPS,
    CLIP_SPEED,
    DEFAULT_TOKEN_ENV,
    MIN_SOURCE_CLIP_SEC,
    OUT_DIR,
    TOKEN_EN_ENV,
    TOKEN_HI_ENV,
    WORK_DIR,
)
from email_notifier import send_usa_failure_email
from story_generator import (
    generate_viral_story,
    load_story_history,
    save_story_history,
)
from tts_engine import synthesize_story_audio_and_captions
from video_assembler import assemble_final_short, extract_preview_snapshots
from youtube_uploader import fetch_channel_performance_insights, upload_usa_short


def _resolve_token_env_for_lang(norm_lang: str) -> str:
    if norm_lang == "hi":
        return TOKEN_HI_ENV if os.environ.get(TOKEN_HI_ENV, "").strip() else DEFAULT_TOKEN_ENV
    return TOKEN_EN_ENV


def run_usa_pipeline(
    lang: str = "en",
    niche: str | None = None,
    keep_work: bool = False,
    out_mp4: Path | None = None,
    tts_backend: str | None = None,
    privacy: str = "none",
    extra_taken_slots: list | None = None,
    token_env_var: str | None = None,
    schedule_region: str | None = None,
    channel_insights: dict | None = None,
    session_used_titles: list | None = None,
    session_used_niches: set | None = None,
    session_used_clips: set | None = None,
) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    norm_lang = "en" if str(lang).lower().startswith("en") else "hi"
    active_tok_env = token_env_var or _resolve_token_env_for_lang(norm_lang)
    region = schedule_region or ("india" if norm_lang == "hi" else "usa")

    print(f"=== Story Shorts Starting [lang={norm_lang.upper()} | region={region.upper()} | token={active_tok_env}] ===", flush=True)
    plan = generate_viral_story(
        lang=norm_lang,
        niche=niche,
        channel_insights=channel_insights,
        extra_avoid_titles=session_used_titles,
        exclude_niches=session_used_niches,
    )
    print(
        f"✓ 8-Beat Story [{plan.niche}]: title='{plan.title}' | lines={len(plan.lines)} | words={plan.total_voice_words}",
        flush=True,
    )
    if session_used_titles is not None:
        session_used_titles.append(plan.title)
    if session_used_niches is not None:
        session_used_niches.add(plan.niche)

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = WORK_DIR / f"job_{norm_lang}_{stamp}"
    job_dir.mkdir(parents=True, exist_ok=True)

    try:
        tts_res = synthesize_story_audio_and_captions(
            lines=plan.lines,
            out_dir=job_dir / "audio",
            lang=norm_lang,
            backend=tts_backend,
        )
        audio_dur = float(tts_res["duration_sec"])
        used_backend = str(tts_res.get("backend") or tts_backend or "chatterbox").upper()
        print(
            f"✓ {used_backend} TTS (audio speed untouched) + ASS ready: duration={audio_dur:.2f}s (lines={tts_res['line_count']})",
            flush=True,
        )

        harvested = harvest_youtube_clips(
            total_duration_sec=audio_dur,
            work_dir=job_dir,
            min_source_sec=MIN_SOURCE_CLIP_SEC,
            speed=CLIP_SPEED,
            exclude_clip_ids=session_used_clips,
        )
        clips_paths = [p for p, _, _ in harvested]
        clip_ids = [vid for _, _, vid in harvested]
        if session_used_clips is not None:
            session_used_clips.update(clip_ids)

        final_mp4 = out_mp4 or (OUT_DIR / f"short_{norm_lang}_{stamp}.mp4")
        assemble_final_short(
            clips_5s=clips_paths,
            audio_path=tts_res["audio_path"],
            ass_path=tts_res["ass_path"],
            fonts_dir=tts_res["font_dir"],
            output_mp4=final_mp4,
            duration_sec=audio_dur,
        )
        snapshots = extract_preview_snapshots(final_mp4, OUT_DIR, duration_sec=audio_dur)

        meta_file = final_mp4.with_name(final_mp4.stem + "_metadata.json")
        meta_payload = {
            "lang": norm_lang,
            "region": region,
            "tts_backend": tts_res.get("backend", "piper"),
            "niche": plan.niche,
            "title": plan.title,
            "description": plan.description,
            "storyboard": plan.storyboard,
            "tags": [],
            "duration_sec": round(audio_dur, 2),
            "youtube_clips_used": clip_ids,
            "api_clips_used": 0,
            "allow_api_clips": ALLOW_API_CLIPS,
            "clip_speed": CLIP_SPEED,
            "effects": "hflip+colorgrade+vignette+unsharp+xfade",
            "voice_words": plan.total_voice_words,
            "snapshots": [str(s) for s in snapshots],
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        meta_file.write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        hist = load_story_history()
        hist["recent_titles"].append(plan.title)
        hist["recent_niches"].append(plan.niche)
        save_story_history(hist)

        upload_res = None
        clean_privacy = (privacy or "none").strip().lower()
        if clean_privacy != "none":
            upload_res = upload_usa_short(
                video_path=final_mp4,
                title=plan.title,
                description=plan.description,
                privacy_status=clean_privacy,
                token_env_var=active_tok_env,
                extra_taken_slots=extra_taken_slots,
                schedule_region=region,
            )

        print(
            f"🎉 READY [{norm_lang.upper()}] -> {final_mp4} ({audio_dur:.2f}s | {len(clips_paths)} clips @ {CLIP_SPEED:.2f}x mirror+grade+xfade)",
            flush=True,
        )
        return {
            "lang": norm_lang,
            "video": str(final_mp4),
            "metadata": str(meta_file),
            "duration_sec": audio_dur,
            "title": plan.title,
            "upload": upload_res,
        }
    finally:
        if not keep_work:
            shutil.rmtree(job_dir, ignore_errors=True)
        # Immediately remove heavy rendered mp4 after successful upload on cloud runners
        if (privacy or "none").strip().lower() != "none" and not keep_work:
            try:
                if (out_mp4 or (OUT_DIR / f"short_{norm_lang}_{stamp}.mp4")).exists():
                    (out_mp4 or (OUT_DIR / f"short_{norm_lang}_{stamp}.mp4")).unlink(missing_ok=True)
            except Exception:
                pass


def run_usa_batch(
    lang: str = "dual",
    count: int = 2,
    niche: str | None = None,
    keep_work: bool = False,
    tts_backend: str | None = "chatterbox",
    privacy: str = "scheduled",
) -> list[dict]:
    """
    Runs either single-layer ('hi' or 'en') or dual-layer ('dual' -> 2 Hindi + 2 English = 4 distinct videos!).
    Every channel self-learns from its OWN top winning videos (views + engagement).
    """
    results: list[dict] = []
    session_used_titles: list[str] = []
    session_used_niches: set[str] = set()
    session_used_clips: set[str] = set()

    norm_mode = str(lang or "dual").strip().lower()
    if norm_mode in ("dual", "both"):
        layers = [
            ("hi", _resolve_token_env_for_lang("hi"), "india"),
            ("en", TOKEN_EN_ENV, "usa"),
        ]
    elif norm_mode.startswith("hi"):
        layers = [("hi", _resolve_token_env_for_lang("hi"), "india")]
    else:
        layers = [("en", TOKEN_EN_ENV if os.environ.get(TOKEN_EN_ENV, "").strip() else DEFAULT_TOKEN_ENV, "usa")]

    try:
        for l_lang, tok_env, region in layers:
            # Gracefully skip English layer if 2nd channel token isn't connected yet
            if (privacy or "none").strip().lower() != "none":
                has_env = bool(os.environ.get(tok_env, "").strip())
                has_local = (BASE_DIR / "token.json").exists() and tok_env == DEFAULT_TOKEN_ENV
                if not has_env and not has_local:
                    print(
                        f"⏭️ Skipping [{l_lang.upper()} / {region.upper()}] layer — secret {tok_env} not configured yet!",
                        flush=True,
                    )
                    continue

            print(f"\n{'#' * 68}\n🌍 LAYER: {l_lang.upper()} ({region.upper()} Audience) | Videos: {count} | Token: {tok_env}\n{'#' * 68}", flush=True)
            insights = None
            if (privacy or "none").strip().lower() != "none":
                insights = fetch_channel_performance_insights(token_env_var=tok_env)

            taken_slots = []
            for idx in range(max(1, int(count))):
                print(f"\n================ [{l_lang.upper()}] VIDEO {idx + 1}/{max(1, int(count))} ================", flush=True)
                res = run_usa_pipeline(
                    lang=l_lang,
                    niche=niche if (idx == 0 and len(layers) == 1) else None,
                    keep_work=keep_work,
                    tts_backend=tts_backend,
                    privacy=privacy,
                    extra_taken_slots=taken_slots,
                    token_env_var=tok_env,
                    schedule_region=region,
                    channel_insights=insights,
                    session_used_titles=session_used_titles,
                    session_used_niches=session_used_niches,
                    session_used_clips=session_used_clips,
                )
                up = res.get("upload") or {}
                if up.get("scheduled_utc") is not None:
                    taken_slots.append(up["scheduled_utc"])
                results.append(res)
        return results
    except Exception as exc:
        try:
            send_usa_failure_email(reason=type(exc).__name__, details=str(exc))
        except Exception:
            pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Dual-Layer Story Shorts Generator (Hindi India + English USA)")
    parser.add_argument("--lang", choices=["dual", "hi", "en", "both"], default="dual", help="'dual' = 2 Hindi + 2 English (4 videos/run)")
    parser.add_argument("--count", type=int, default=2, help="Videos per layer (default 2 -> 4 total in dual mode)")
    parser.add_argument("--privacy", choices=["none", "scheduled", "public", "unlisted", "private"], default="scheduled")
    parser.add_argument("--niche", type=str, default=None, help="Optional single-layer topic niche override")
    parser.add_argument("--tts", choices=["chatterbox", "piper", "auto", "omnivoice"], default="chatterbox")
    parser.add_argument("--keep-work", action="store_true")
    args = parser.parse_args()
    run_usa_batch(
        lang=args.lang,
        count=args.count,
        niche=args.niche,
        keep_work=args.keep_work,
        tts_backend=args.tts,
        privacy=args.privacy,
    )


if __name__ == "__main__":
    main()
