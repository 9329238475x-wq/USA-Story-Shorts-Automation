"""Verification suite for USA-Automation inside C:/Live-Automation/USA-Automation."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import clip_harvester
import config
import email_notifier
import push_to_kaggle_usa
import story_generator
import tts_engine
import usa_pipeline
import video_assembler
import youtube_uploader


def test_channels_and_keys() -> None:
    ch = clip_harvester.load_satisfying_channels()
    assert len(ch) == 10, f"Expected 10 satisfying channels, got {len(ch)}"
    removed = {
        "@cakelegend", "@3d4func4d", "@nadiiami", "@artcraftblend",
        "@hydraulicpresschannel", "@relajantesoapasmr", "@paintmixeverything",
        "@oldforgecreations", "@cookming", "@kawaken_3dcg",
    }
    present = {c["handle"].lower() for c in ch}
    assert not (removed & present), f"Removed channels still present: {removed & present}"
    assert all(c["shorts_url"].endswith("/shorts") and c.get("uploads_playlist_id") for c in ch)
    assert config.load_gemini_api_key(), "Missing Gemini API key"
    assert config.MIN_SOURCE_CLIP_SEC == 5.0
    assert config.PREFERRED_CLIP_SEC == 30.0
    assert abs(config.CLIP_SPEED - 1.70) < 1e-6
    assert config.ALLOW_API_CLIPS is False
    print("PASS: 10 clean satisfying channels + YouTube-only full-clip @ 1.70x config verified.")


def test_story_generator_mock() -> None:
    fake_lines = [
        {"voice": "मेरी बहन ने मेरे पेट पर हाथ रखकर कहा बच्चा मुझे दे दो।", "caption": "Meri behen ne kaha baccha mujhe de do"}
        for _ in range(12)
    ]
    fake_payload = {
        "candidates": [{
            "content": {
                "parts": [
                    {"thought": True, "text": "thinking"},
                    {"text": json.dumps({
                        "title": "Behen Ki Sharmnaak Maang",
                        "description": "Wait till the end for the courtroom bombshell.",
                        "hashtags": ["inheritance", "familycourt", "deedtwist", "notaryfraud", "secretrecording"],
                        "storyboard": {
                            "beat1_shock_hook": "Sister demands baby",
                            "beat2_stakes": "Family celebration",
                            "beat3_foreshadow_clue": "Hidden audio recorder",
                            "beat4_escalation": "Confrontation at dinner",
                            "beat5_first_chocolate_taste": "Played recording cracking lie",
                            "beat6_cliffhanger_cutoff": "Second impossible name appears on page two",
                        },
                        "lines": fake_lines,
                    })},
                ]
            }
        }],
        "usageMetadata": {"totalTokenCount": 900},
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = fake_payload

    story_generator._LAST_CALL_MONO = 0.0
    mock_503 = MagicMock()
    mock_503.status_code = 503
    mock_503.text = "overloaded"
    with patch.object(story_generator.requests, "post", side_effect=[mock_503, mock_503, mock_resp]) as pm, \
         patch.object(story_generator.time, "sleep"):
        plan = story_generator.generate_viral_story(lang="hi", api_key="AQ.mock_test")
        assert pm.call_count == 3, f"Expected 503 failover to next Gemini model, got {pm.call_count}"
        assert len(plan.lines) == 12
        assert plan.storyboard.get("beat1_shock_hook") == "Sister demands baby"
        assert plan.title == "Behen Ki Sharmnaak Maang"
        desc_hashtags = [w for w in plan.description.split() if w.startswith("#")]
        assert 45 <= len(desc_hashtags) <= 58, f"Expected 45-58 #hashtags, got {len(desc_hashtags)}"
        assert "#inheritance" in desc_hashtags and "src:" not in plan.description.lower()
        assert len(plan.tags) >= 20 and len(",".join(plan.tags)) <= 500
        assert all(all(ord(ch) < 128 for ch in l.caption) for l in plan.lines)
    print(f"PASS: Gemini 6-beat cliffhanger, {len(desc_hashtags)} description #hashtags & {len(plan.tags)} YT tags verified.")


def test_real_piper_and_ffmpeg_render() -> None:
    assert tts_engine.resolve_tts_backend("auto") == "piper", "Default TTS backend must be Piper Male!"
    assert config.VOICE_MODELS["en"] == "en_US-ryan-high.onnx", f"Expected male en_US-ryan-high, got {config.VOICE_MODELS['en']}"
    lines = [
        story_generator.StoryLine(
            voice="My entitled aunt walked into my living room and demanded the keys to my house.",
            caption="Aunt demanded my house keys",
        ),
        story_generator.StoryLine(
            voice="Everyone froze in shock until my lawyer pulled out the real deed.",
            caption="Lawyer pulled out the real deed",
        ),
    ]
    with tempfile.TemporaryDirectory(prefix="usa_verify_") as td:
        tmp = Path(td)
        tts_res = tts_engine.synthesize_story_audio_and_captions(lines, out_dir=tmp / "aud", lang="en")
        assert tts_res["backend"] == "piper"
        assert tts_res["audio_path"].exists()
        assert tts_res["ass_path"].exists()
        dur = tts_res["duration_sec"]
        assert 4.0 <= dur <= 20.0, f"Unexpected test duration: {dur}"

        # Reject <5s clip, keep FULL <30s clip (15s -> 8.8s @ 1.70x) AND FULL >=30s clip (32s -> 18.8s @ 1.70x)
        tiny_raw = tmp / "too_tiny.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=3", "-c:v", "libx264", str(tiny_raw)],
            capture_output=True, check=True,
        )
        assert clip_harvester._normalize_full_clip_speed(tiny_raw, tmp / "bad.mp4") == 0.0, "Must reject <5s clips!"

        short15 = tmp / "full_15s.mp4"
        norm15 = tmp / "full_15_170x.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=15", "-c:v", "libx264", str(short15)],
            capture_output=True, check=True,
        )
        out15 = clip_harvester._normalize_full_clip_speed(short15, norm15)
        assert 8.3 <= out15 <= 9.3, f"Expected ~15/1.70=8.8s full <30s clip, got {out15:.2f}s"

        raw30 = tmp / "full_32s.mp4"
        norm = tmp / "full_170x.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=32", "-c:v", "libx264", str(raw30)],
            capture_output=True, check=True,
        )
        out_dur = clip_harvester._normalize_full_clip_speed(raw30, norm)
        assert 18.0 <= out_dur <= 19.5, f"Expected ~32/1.70=18.8s full clip, got {out_dur:.2f}s"
        clips = [norm15, norm]

        out_mp4 = tmp / "verify_out.mp4"
        video_assembler.assemble_final_short(
            clips_5s=clips,
            audio_path=tts_res["audio_path"],
            ass_path=tts_res["ass_path"],
            fonts_dir=tts_res["font_dir"],
            output_mp4=out_mp4,
            duration_sec=dur,
        )
        assert out_mp4.exists() and out_mp4.stat().st_size > 40_000
        pr = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type", "-of", "json", str(out_mp4)],
            text=True,
        ))
        streams = pr.get("streams", [])
        vs = [s for s in streams if s["codec_type"] == "video"][0]
        as_ = [s for s in streams if s["codec_type"] == "audio"][0]
        assert vs["width"] == 1080 and vs["height"] == 1920
        assert as_["codec_type"] == "audio"
        print(f"PASS: Male Piper TTS (en_US-ryan-high) + ASS Pop Captions + full >=30s YT clip @ 1.70x + 1080x1920 render verified ({dur:.2f}s).")


def test_omnivoice_cpu_engine_mock() -> None:
    import types
    import numpy as np

    class _FakeTensor:
        def __init__(self, arr):
            self._arr = np.asarray(arr, dtype=np.float32)

        def unsqueeze(self, _dim):
            return self

        def detach(self):
            return self

        def cpu(self):
            return self

        def float(self):
            return self

        def numpy(self):
            return self._arr

    calls = []

    class _FakeOmniVoiceModel:
        sampling_rate = 24000

        @classmethod
        def from_pretrained(cls, model_dir, **kwargs):
            calls.append(("from_pretrained", model_dir, kwargs))
            return cls()

        def create_voice_clone_prompt(self, ref_audio, ref_text=None, preprocess_prompt=True):
            assert ref_text, "ref_text must always be provided to avoid Whisper download!"
            calls.append(("create_voice_clone_prompt", ref_text))
            return {"anchor_ref_text": ref_text}

        def generate(self, text, **kwargs):
            calls.append(("generate", text, kwargs.get("language"), kwargs.get("instruct"), kwargs.get("voice_clone_prompt") is not None, kwargs.get("num_step")))
            if isinstance(text, list):
                # Return lengths proportional to text length so out-of-order sorting is testable
                return [np.full(int(24000 * max(0.6, len(t) * 0.03)), 0.15, dtype=np.float32) for t in text]
            return [np.full(int(24000 * 1.1), 0.15, dtype=np.float32)]

    fake_torch = types.ModuleType("torch")
    fake_torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    fake_torch.float16 = "fp16"
    fake_torch.float32 = "fp32"
    fake_torch.Tensor = _FakeTensor
    fake_torch.from_numpy = lambda arr: _FakeTensor(arr)
    fake_torch.set_num_threads = lambda n: calls.append(("set_num_threads", n))

    fake_omni_mod = types.ModuleType("omnivoice")
    fake_omni_mod.OmniVoice = _FakeOmniVoiceModel

    with tempfile.TemporaryDirectory(prefix="omni_mock_") as td:
        tmp = Path(td)
        fake_model_dir = tmp / "OmniVoice"
        fake_model_dir.mkdir(parents=True, exist_ok=True)
        (fake_model_dir / "model.safetensors").write_bytes(b"0" * 2048)
        (fake_model_dir / "config.json").write_text("{}", encoding="utf-8")

        tts_engine._OMNIVOICE_CACHE.clear()
        test_lines = [
            story_generator.StoryLine(voice="Short opening line anchor.", caption="Short opening line anchor"),
            story_generator.StoryLine(voice="Second line which is much longer to force batch ordering.", caption="Second line much longer"),
            story_generator.StoryLine(voice="Tiny third.", caption="Tiny third"),
            story_generator.StoryLine(voice="Fourth medium length narration line.", caption="Fourth medium narration"),
        ]
        orig_omni = config.os.environ.get("OMNIVOICE_MODEL_DIR")
        config.os.environ["OMNIVOICE_MODEL_DIR"] = str(fake_model_dir)
        try:
            with patch.dict(sys.modules, {"torch": fake_torch, "omnivoice": fake_omni_mod}):
                raw_wav = tmp / "raw.wav"
                tjson = tmp / "timings.json"
                meta = tts_engine._synthesize_with_omnivoice(
                    lines=test_lines,
                    norm_lang="en",
                    raw_wav=raw_wav,
                    timings_json=tjson,
                )
        finally:
            tts_engine._OMNIVOICE_CACHE.clear()
            if orig_omni is None:
                config.os.environ.pop("OMNIVOICE_MODEL_DIR", None)
            else:
                config.os.environ["OMNIVOICE_MODEL_DIR"] = orig_omni

        assert raw_wav.exists() and raw_wav.stat().st_size > 10_000
        timings = meta["timings"]
        assert [t["caption"] for t in timings] == [l.caption for l in test_lines], "Batch sorting broke line order!"
        assert any(c[0] == "from_pretrained" and c[2].get("load_asr") is False and c[2].get("device_map") == "cpu" for c in calls)
        assert any(c[0] == "create_voice_clone_prompt" for c in calls)
        assert any(c[0] == "set_num_threads" for c in calls)
        assert any(c[0] == "generate" and c[4] is True for c in calls), "Remaining batches must reuse anchor voice_clone_prompt!"
    print("PASS: OmniVoice CPU staging, thread tuning, anchor voice lock, and batch-ordered timing verified.")


def test_kaggle_bundle_and_notebook() -> None:
    import io
    import tarfile
    import base64

    b64 = push_to_kaggle_usa._build_app_bundle_b64()
    raw = base64.b64decode(b64)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
        names = set(tf.getnames())
    assert "usa_pipeline.py" in names
    assert "tts_engine.py" in names
    assert "channels/satisfying_channels.json" in names
    assert "assets/fonts/Poppins-ExtraBold.ttf" in names
    assert not any("gemini_config" in n or "token.json" in n or "kaggle.json" in n for n in names)

    nb = push_to_kaggle_usa._build_notebook({"GEMINI_API_KEY": "test", "USA_LANGS": "en", "USA_TTS_BACKEND": "piper"}, b64)
    assert len(nb["cells"]) >= 2
    first_code = next(c for c in nb["cells"] if c["cell_type"] == "code")
    joined = "".join(first_code["source"])
    assert "_RUNTIME_ENV_B64" in joined and "_APP_BUNDLE_B64" in joined
    print("PASS: Kaggle CPU notebook injection and clean app bundle verified.")


def test_usa_am_pm_scheduler() -> None:
    from datetime import datetime, timezone

    # Simulate single daily trigger finishing around 11:35 UTC on winter date (EST = UTC-5 -> 6:35 AM NY)
    now_est = datetime(2026, 12, 15, 11, 35, tzinfo=timezone.utc)
    iso1, lbl1, dt1 = youtube_uploader.next_usa_publish_slot(now_utc=now_est, taken_slots=[])
    iso2, lbl2, dt2 = youtube_uploader.next_usa_publish_slot(now_utc=now_est, taken_slots=[dt1])
    assert iso1 == "2026-12-15T14:00:00Z", f"Expected 9:00 AM EST (14:00Z), got {iso1} ({lbl1})"
    assert iso2 == "2026-12-16T00:00:00Z", f"Expected 7:00 PM EST (00:00Z next UTC day), got {iso2} ({lbl2})"
    assert (dt2 - dt1).total_seconds() == 10 * 3600

    # Simulate summer EDT date (UTC-4 -> 11:35 UTC = 7:35 AM EDT -> 9 AM EDT=13:00Z, 7 PM EDT=23:00Z)
    now_edt = datetime(2026, 7, 15, 11, 35, tzinfo=timezone.utc)
    iso3, lbl3, dt3 = youtube_uploader.next_usa_publish_slot(now_utc=now_edt, taken_slots=[])
    iso4, lbl4, dt4 = youtube_uploader.next_usa_publish_slot(now_utc=now_edt, taken_slots=[dt3])
    assert iso3 == "2026-07-15T13:00:00Z", f"Expected 9:00 AM EDT (13:00Z), got {iso3} ({lbl3})"
    assert iso4 == "2026-07-15T23:00:00Z", f"Expected 7:00 PM EDT (23:00Z), got {iso4} ({lbl4})"
    print(f"PASS: USA AM+PM timezone scheduler verified (EST: {lbl1} & {lbl2}; EDT: {lbl3} & {lbl4}).")


def test_gmail_upload_alert_mock() -> None:
    sent_msgs = []

    class _FakeSMTP:
        def __init__(self, host, port, timeout=20):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def login(self, u, p):
            assert u == "sender@gmail.com" and p == "apppass123"

        def send_message(self, msg):
            sent_msgs.append(msg)

    with patch.dict(
        config.os.environ,
        {
            "GMAIL_USER": "sender@gmail.com",
            "GMAIL_APP_PASSWORD": "app pass 123",
            "NOTIFY_TO_EMAIL": "target@gmail.com",
        },
        clear=False,
    ), patch.object(email_notifier.smtplib, "SMTP_SSL", _FakeSMTP):
        ok = email_notifier.send_usa_upload_email(
            watch_url="https://www.youtube.com/shorts/abc123xyz",
            title="Test USA Shocking Ending",
            visibility_label="15 Dec 09:00 AM EST (07:30 PM IST)",
            channel_title="Test USA Channel",
            lang="en",
        )
        assert ok is True
        assert len(sent_msgs) == 1
        assert sent_msgs[0]["To"] == "target@gmail.com"
        assert "abc123xyz" in sent_msgs[0].as_string()
    print("PASS: Gmail upload alert HTML email delivery verified.")


def main() -> None:
    test_channels_and_keys()
    test_story_generator_mock()
    test_omnivoice_cpu_engine_mock()
    test_kaggle_bundle_and_notebook()
    test_usa_am_pm_scheduler()
    test_gmail_upload_alert_mock()
    test_real_piper_and_ffmpeg_render()
    print("\nALL USA-AUTOMATION VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
