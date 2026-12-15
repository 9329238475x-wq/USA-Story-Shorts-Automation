"""
USA-Automation Main Orchestrator (3-Minute Story Shorts over First-5s Satisfying Clips)
========================================================================================
- Writes everything inside C:/Live-Automation/USA-Automation.
- Testing mode: --lang hi (Hindi Piper narration + crisp Hinglish Pop Captions).
- Target USA mode: --lang en (American English Piper narration + English Pop Captions).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import tempfile

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from clip_harvester import harvest_youtube_clips
from config import ALLOW_API_CLIPS, CLIP_SPEED, MIN_SOURCE_CLIP_SEC, OUT_DIR, WORK_DIR
from story_generator import (
    generate_viral_story,
    load_story_history,
    save_story_history,
)
from tts_engine import synthesize_story_audio_and_captions
from video_assembler import assemble_final_short, extract_preview_snapshots
from email_notifier import send_usa_failure_email
from youtube_uploader import upload_usa_short


def run_usa_pipeline(
    lang: str = "en",
    niche: str | None = None,
    keep_work: bool = False,
    out_mp4: Path | None = None,
    tts_backend: str | None = None,
    privacy: str = "none",
    extra_taken_slots: list | None = None,
) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    norm_lang = "en" if str(lang).lower().startswith("en") else "hi"

    print(f"=== USA-Automation Starting [lang={norm_lang}] ===", flush=True)
    plan = generate_viral_story(lang=norm_lang, niche=niche)
    print(
        f"✓ Story ready [{plan.niche}]: title='{plan.title}' | lines={len(plan.lines)} | words={plan.total_voice_words}",
        flush=True,
    )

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
        used_backend = str(tts_res.get("backend") or tts_backend or "auto").upper()
        print(
            f"✓ {used_backend} TTS + ASS captions ready: duration={audio_dur:.2f}s (tempo={tts_res['tempo_applied']:.2f}x, lines={tts_res['line_count']})",
            flush=True,
        )

        harvested = harvest_youtube_clips(
            total_duration_sec=audio_dur,
            work_dir=job_dir,
            min_source_sec=MIN_SOURCE_CLIP_SEC,
            speed=CLIP_SPEED,
        )
        clips_paths = [p for p, _, _ in harvested]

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
            "tts_backend": tts_res.get("backend", "auto"),
            "niche": plan.niche,
            "title": plan.title,
            "description": plan.description,
            "storyboard": plan.storyboard,
            "tags": plan.tags,
            "duration_sec": round(audio_dur, 2),
            "youtube_clips_used": [vid for _, _, vid in harvested],
            "api_clips_used": 0,
            "allow_api_clips": ALLOW_API_CLIPS,
            "min_source_clip_sec": MIN_SOURCE_CLIP_SEC,
            "clip_speed": CLIP_SPEED,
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
                tags=plan.tags,
                privacy_status=clean_privacy,
                extra_taken_slots=extra_taken_slots,
            )

        print(f"🎉 RENDERED FINAL SHORT -> {final_mp4} ({audio_dur:.2f}s, {len(clips_paths)} full YT clips @ {CLIP_SPEED:.2f}x)", flush=True)
        return {
            "video": str(final_mp4),
            "metadata": str(meta_file),
            "snapshots": [str(s) for s in snapshots],
            "duration_sec": audio_dur,
            "title": plan.title,
            "upload": upload_res,
        }
    finally:
        if not keep_work:
            shutil.rmtree(job_dir, ignore_errors=True)


def run_usa_batch(
    lang: str = "en",
    count: int = 1,
    niche: str | None = None,
    keep_work: bool = False,
    tts_backend: str | None = None,
    privacy: str = "none",
) -> list[dict]:
    """Generate and optionally upload `count` distinct videos in one trigger (slot-spaced AM/PM)."""
    results: list[dict] = []
    session_taken_slots = []
    try:
        for idx in range(max(1, int(count))):
            print(f"\n================ VIDEO {idx + 1}/{max(1, int(count))} ================", flush=True)
            res = run_usa_pipeline(
                lang=lang,
                niche=niche if idx == 0 else None,
                keep_work=keep_work,
                tts_backend=tts_backend,
                privacy=privacy,
                extra_taken_slots=session_taken_slots,
            )
            up = res.get("upload") or {}
            if up.get("scheduled_utc") is not None:
                session_taken_slots.append(up["scheduled_utc"])
            results.append(res)
        return results
    except Exception as exc:
        try:
            send_usa_failure_email(reason=type(exc).__name__, details=str(exc))
        except Exception:
            pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="USA-Automation 3-Min Satisfying Story Shorts Generator")
    parser.add_argument("--lang", choices=["hi", "en"], default="en", help="'en' for USA English (default), 'hi' for Hindi voice")
    parser.add_argument("--count", type=int, default=1, help="Number of distinct videos to generate in one trigger (e.g. 2 for AM+PM)")
    parser.add_argument("--privacy", choices=["none", "scheduled", "public", "unlisted", "private"], default="none", help="YouTube upload privacy mode")
    parser.add_argument("--niche", type=str, default=None, help="Optional topic niche override")
    parser.add_argument("--tts", choices=["piper", "auto", "omnivoice"], default="piper", help="TTS engine backend (default: piper male)")
    parser.add_argument("--keep-work", action="store_true", help="Preserve intermediate work/ folder")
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
