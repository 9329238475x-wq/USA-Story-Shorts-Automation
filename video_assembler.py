"""Final 1080x1920 MP4 Assembler (Concatted 5s Clips + Piper Master Audio + Pop Captions)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
from typing import List

from config import FPS, OUT_H, OUT_W


def _ffmpeg_escape(path: Path) -> str:
    return path.resolve().as_posix().replace(":", r"\:")


def assemble_final_short(
    clips_5s: List[Path],
    audio_path: Path,
    ass_path: Path,
    fonts_dir: Path,
    output_mp4: Path,
    duration_sec: float,
) -> Path:
    """Join all 5s 1080x1920 clips seamlessly, burn Pop-on ASS captions, and mux Piper audio."""
    if not clips_5s:
        raise ValueError("clips_5s cannot be empty")
    output_mp4 = Path(output_mp4)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="usa_concat_") as td:
        concat_txt = Path(td) / "clips.txt"
        lines = [f"file '{p.resolve().as_posix()}'" for p in clips_5s]
        concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

        ass_esc = _ffmpeg_escape(ass_path)
        fonts_esc = _ffmpeg_escape(fonts_dir)

        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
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
