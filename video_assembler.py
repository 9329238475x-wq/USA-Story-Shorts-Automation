"""Final 1080x1920 MP4 Assembler (1.90x Mirrored Graded Clips + Smooth Transitions + Piper Audio + Pop Captions)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
from typing import List

from config import FPS, OUT_H, OUT_W

TRANSITIONS = ("fade", "smoothleft", "dissolve", "smoothright", "wipeleft", "circleopen")
TRANS_DUR = 0.35


def _ffmpeg_escape(path: Path) -> str:
    return path.resolve().as_posix().replace(":", r"\:")


def _probe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            text=True,
            timeout=15,
        ).strip()
        return max(0.0, float(out))
    except Exception:
        return 0.0


def _build_xfade_base(clips: List[Path], durations: List[float], out_base: Path) -> Path:
    """Stitch normalized clips with smooth cinematic xfade transitions (no audio)."""
    if len(clips) == 1:
        return clips[0]

    # Limit direct xfade graph size to keep RAM/CPU clean on 4-core runners by chunking <= 12 clips
    if len(clips) > 12:
        chunks: List[Path] = []
        td = out_base.parent
        for ci in range(0, len(clips), 10):
            sub_c = clips[ci : ci + 10]
            sub_d = durations[ci : ci + 10]
            if len(sub_c) == 1:
                chunks.append(sub_c[0])
            else:
                cp = td / f"_xfchunk_{ci // 10}.mp4"
                _build_xfade_base(sub_c, sub_d, cp)
                chunks.append(cp)
        chunk_durs = [_probe_duration(c) for c in chunks]
        return _build_xfade_base(chunks, chunk_durs, out_base)

    inputs: List[str] = []
    for c in clips:
        inputs.extend(["-i", str(c)])

    # Ensure every clip is long enough for TRANS_DUR overlap
    safe_t = min(TRANS_DUR, max(0.12, min(durations) * 0.25))
    parts: List[str] = []
    prev_label = "0:v"
    running_dur = durations[0]
    for i in range(1, len(clips)):
        tr = TRANSITIONS[(i - 1) % len(TRANSITIONS)]
        offset = max(0.05, running_dur - safe_t)
        out_label = f"vxf{i}"
        parts.append(
            f"[{prev_label}][{i}:v]xfade=transition={tr}:duration={safe_t:.3f}:offset={offset:.3f}[{out_label}]"
        )
        prev_label = out_label
        running_dur = offset + durations[i]

    flt = ";".join(parts)
    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", flt,
        "-map", f"[{prev_label}]",
        "-an",
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        str(out_base),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not out_base.exists():
        raise RuntimeError(f"xfade build failed: {(proc.stderr or '')[-800:]}")
    return out_base


def assemble_final_short(
    clips_5s: List[Path],
    audio_path: Path,
    ass_path: Path,
    fonts_dir: Path,
    output_mp4: Path,
    duration_sec: float,
) -> Path:
    """Join 1.90x mirrored/graded clips with smooth xfade transitions, burn ASS captions, and mux untouched Piper audio."""
    if not clips_5s:
        raise ValueError("clips_5s cannot be empty")
    output_mp4 = Path(output_mp4)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="usa_concat_") as td:
        td_path = Path(td)
        durs = [_probe_duration(p) for p in clips_5s]
        use_xfade = len(clips_5s) >= 2 and all(d >= 0.8 for d in durs)

        base_vid: Path | None = None
        if use_xfade:
            try:
                base_vid = _build_xfade_base(clips_5s, durs, td_path / "_xfade_base.mp4")
            except Exception as exc:
                print(f"⚠️ xfade fallback to clean concat ({str(exc)[:120]})", flush=True)
                base_vid = None

        ass_esc = _ffmpeg_escape(ass_path)
        fonts_esc = _ffmpeg_escape(fonts_dir)

        if base_vid is not None and base_vid.exists():
            cmd_in = ["-i", str(base_vid)]
        else:
            concat_txt = td_path / "clips.txt"
            lines = [f"file '{p.resolve().as_posix()}'" for p in clips_5s]
            concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
            cmd_in = ["-f", "concat", "-safe", "0", "-i", str(concat_txt)]

        cmd = [
            "ffmpeg", "-y",
            *cmd_in,
            "-i", str(audio_path),
            "-vf", f"ass='{ass_esc}':fontsdir='{fonts_esc}',fps={FPS},format=yuv420p",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-t", f"{duration_sec:.3f}",
            "-r", str(FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_mp4),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg final assembly failed:\n{proc.stderr[-1500:]}")

    return output_mp4


def extract_preview_snapshots(video_mp4: Path, out_dir: Path, duration_sec: float) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamps = [1.5, min(max(5.0, duration_sec * 0.4), max(5.0, duration_sec - 2.0)), max(2.0, duration_sec - 4.0)]
    saved: List[Path] = []
    for idx, ts in enumerate(stamps, 1):
        jpg = out_dir / f"{video_mp4.stem}_preview_{idx}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(video_mp4), "-frames:v", "1", str(jpg)],
            capture_output=True, check=False,
        )
        if jpg.exists():
            saved.append(jpg)
    return saved
