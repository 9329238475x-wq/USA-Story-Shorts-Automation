"""Piper Male TTS Synthesizer + 1-2 Word Pop-on ASS Caption Generator."""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import (
    CHATTERBOX_CFG_WEIGHT,
    CHATTERBOX_EXAGGERATION,
    CHATTERBOX_REPETITION_PENALTY,
    CHATTERBOX_T3_MODEL,
    CHATTERBOX_TEMPERATURE,
    DEFAULT_TTS_BACKEND,
    OMNIVOICE_CPU_BATCH,
    OMNIVOICE_CPU_NUM_STEP,
    OMNIVOICE_INSTRUCT,
    OUT_H,
    OUT_W,
    TARGET_MAX_SEC,
    ensure_piper_voice,
    resolve_clone_voice_ref,
    resolve_font_path,
    resolve_piper_python,
    stage_omnivoice_fast_dir,
)
from story_generator import StoryLine

_OMNIVOICE_CACHE: Dict[str, Any] = {}
_CHATTERBOX_CACHE: Dict[str, Any] = {}

# Clean in-process Piper worker executed via resolve_piper_python() so it works from any shell/venv
_PIPER_WORKER_CODE = r"""
import json, struct, sys, wave
from pathlib import Path
try:
    from piper_tts import PiperVoice
    from piper_tts.config import SynthesisConfig
except ImportError:
    from piper import PiperVoice
    from piper.config import SynthesisConfig

cfg_path = Path(sys.argv[1])
job = json.loads(cfg_path.read_text(encoding="utf-8"))

voice = PiperVoice.load(job["model_path"])
sr = int(voice.config.sample_rate)
syn_cfg = SynthesisConfig(
    length_scale=float(job["length_scale"]),
    noise_scale=0.667,
    noise_w_scale=0.8,
    normalize_audio=True,
    sentence_silence=0.0,
)

def trim_silence_pcm16(pcm_bytes: bytes, sr: int, thresh: int = 240, pad_ms: int = 35) -> bytes:
    n = len(pcm_bytes) // 2
    if n == 0:
        return b""
    samples = struct.unpack(f"<{n}h", pcm_bytes)
    first = 0
    while first < n and abs(samples[first]) < thresh:
        first += 1
    last = n - 1
    while last > first and abs(samples[last]) < thresh:
        last -= 1
    if first >= last:
        return b""
    pad = int(sr * pad_ms / 1000)
    s = max(0, first - pad)
    e = min(n, last + pad + 1)
    return pcm_bytes[s * 2 : e * 2]

gap_samples = int(sr * float(job.get("gap_sec", 0.06)))
gap_bytes = b"\x00\x00" * gap_samples

all_pcm = bytearray()
timings = []
cursor_samples = 0

for idx, line in enumerate(job["lines"]):
    raw_pcm = bytearray()
    for chunk in voice.synthesize(line["voice"], syn_config=syn_cfg, include_alignments=False):
        raw_pcm.extend(chunk.audio_int16_bytes)
    trimmed = trim_silence_pcm16(bytes(raw_pcm), sr=sr)
    if not trimmed:
        continue
    n_samples = len(trimmed) // 2
    t0 = cursor_samples / sr
    t1 = (cursor_samples + n_samples) / sr
    timings.append({
        "index": idx,
        "caption": line["caption"],
        "start": t0,
        "end": t1,
    })
    all_pcm.extend(trimmed)
    cursor_samples += n_samples
    if idx < len(job["lines"]) - 1:
        all_pcm.extend(gap_bytes)
        cursor_samples += gap_samples

out_wav = Path(job["out_wav"])
out_wav.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(out_wav), "wb") as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(sr)
    wf.writeframes(bytes(all_pcm))

meta_out = {
    "sample_rate": sr,
    "duration_sec": cursor_samples / sr,
    "timings": timings,
}
Path(job["out_json"]).write_text(json.dumps(meta_out, ensure_ascii=False), encoding="utf-8")
"""


def _group_words_into_bursts(caption: str) -> List[Tuple[str, float]]:
    """
    Split a sentence into punchy 1-2 word visual bursts with relative phonetic/char weights.
    Short pairs (<= 11 chars) group into 2 words; longer dramatic words stay 1 solo burst.
    """
    tokens = [t.strip() for t in re.split(r"\s+", caption.strip()) if t.strip()]
    if not tokens:
        return []

    bursts: List[str] = []
    i = 0
    while i < len(tokens):
        w1 = tokens[i]
        w1_clean = re.sub(r"[^A-Za-z0-9]", "", w1)
        if i + 1 < len(tokens):
            w2 = tokens[i + 1]
            w2_clean = re.sub(r"[^A-Za-z0-9]", "", w2)
            # Solo long word OR natural pause punctuation stays solo
            if (
                len(w1_clean) <= 6
                and len(w2_clean) <= 6
                and (len(w1_clean) + len(w2_clean)) <= 10
                and not w1.endswith((".", "!", "?", ","))
            ):
                bursts.append(f"{w1} {w2}")
                i += 2
                continue
        bursts.append(w1)
        i += 1

    weighted: List[Tuple[str, float]] = []
    for b in bursts:
        chars = max(2, len(re.sub(r"[^A-Za-z0-9]", "", b)))
        pause_bonus = 1.8 if b.endswith((".", "!", "?")) else (0.9 if b.endswith(",") else 0.0)
        weighted.append((b.upper(), float(chars) + 2.0 + pause_bonus))
    return weighted


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    cs = int(round(sec * 100.0))
    h = cs // 360000
    cs %= 360000
    m = cs // 6000
    cs %= 6000
    s = cs // 100
    cs %= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_pop_captions_ass(
    sentence_timings: List[Dict[str, Any]],
    out_ass: Path,
    font_name: str = "Poppins ExtraBold",
) -> Path:
    """Create crisp centered 1-2 word Pop-on .ass subtitles matching viral Shorts channels."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {OUT_W}\n"
        f"PlayResY: {OUT_H}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: PopCap,{font_name},94,&H00FFFFFF,&H000000FF,&H00000000,&HAA000000,"
        "-1,0,0,0,100,100,0,0,1,9,4,5,60,60,0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: List[str] = []
    for item in sentence_timings:
        s0 = float(item["start"])
        s1 = float(item["end"])
        span = max(0.12, s1 - s0)
        bursts = _group_words_into_bursts(str(item["caption"]))
        if not bursts:
            continue
        total_w = sum(w for _, w in bursts)
        cursor = s0
        for idx, (text, weight) in enumerate(bursts):
            dur = span * (weight / total_w) if idx < len(bursts) - 1 else max(0.08, s1 - cursor)
            end_t = min(s1, cursor + dur)
            if end_t - cursor < 0.05:
                end_t = min(s1 + 0.05, cursor + 0.05)
            # Subtle punchy pop-in zoom + slight yellow/gold highlight on occasional emphasis?! No, crisp pure white matches top 5 refs
            safe_txt = text.replace("{", "").replace("}", "").replace("\\", "")
            # Slight dynamic font resize if single extra-long word (>11 chars)
            fs_override = "\\fs78" if len(safe_txt) >= 12 else ""
            tag = f"{{{fs_override}\\fscx114\\fscy114\\t(0,65,\\fscx100\\fscy100)}}"
            events.append(
                f"Dialogue: 0,{_fmt_ass_time(cursor)},{_fmt_ass_time(end_t)},PopCap,,0,0,0,,{tag}{safe_txt}"
            )
            cursor = end_t

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_ass


def resolve_tts_backend(backend: Optional[str] = None) -> str:
    """Resolve TTS engine: Chatterbox Multilingual v2 (voice cloning) is the default; Piper fallback supported."""
    choice = (backend or DEFAULT_TTS_BACKEND or "chatterbox").strip().lower()
    if choice in ("chatterbox", "chatterbox-v2", "chatterbox_v2", "cb", "auto"):
        return "chatterbox"
    if choice in ("omnivoice", "omni"):
        return "omnivoice"
    return "piper"


def _load_chatterbox_v2_cached() -> Tuple[Any, int, str]:
    """Load ChatterboxMultilingualTTS (t3_model='v2') once per run and cache in memory."""
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    cached = _CHATTERBOX_CACHE.get("instance")
    if cached is not None:
        return cached, int(_CHATTERBOX_CACHE["sr"]), str(_CHATTERBOX_CACHE["device"])

    cpu_threads = max(1, os.cpu_count() or 4)
    os.environ.setdefault("OMP_NUM_THREADS", str(cpu_threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(cpu_threads))

    use_cuda = torch.cuda.is_available()
    device = "cuda" if use_cuda else "cpu"
    if not use_cuda:
        torch.set_num_threads(cpu_threads)

    t0 = time.time()
    print(f"Loading Chatterbox Multilingual TTS (t3_model={CHATTERBOX_T3_MODEL}) on {device} (threads={cpu_threads})...", flush=True)
    try:
        model = ChatterboxMultilingualTTS.from_pretrained(device=device, t3_model=CHATTERBOX_T3_MODEL)
    except TypeError:
        # Older PyPI chatterbox-tts defaults directly to t3_mtl23ls_v2.safetensors
        model = ChatterboxMultilingualTTS.from_pretrained(device=device)

    sr = int(getattr(model, "sr", 24000))
    _CHATTERBOX_CACHE["instance"] = model
    _CHATTERBOX_CACHE["sr"] = sr
    _CHATTERBOX_CACHE["device"] = device
    _CHATTERBOX_CACHE["prepared_ref"] = None
    print(f"✓ Chatterbox v2 ready in {time.time() - t0:.1f}s (sr={sr}Hz, device={device})", flush=True)
    return model, sr, device


def _synthesize_with_chatterbox_v2(
    lines: List[StoryLine],
    norm_lang: str,
    raw_wav: Path,
    timings_json: Path,
) -> Dict[str, Any]:
    """
    Synthesize all story lines via Chatterbox Multilingual v2 with cached zero-shot voice cloning.
    Supports both Hindi ('hi') and English ('en'), keeps narration speed natural & untouched,
    and writes exact line timings for locked 1-2 word Pop-on ASS captions.
    """
    model, sr, device = _load_chatterbox_v2_cached()
    ref_wav = resolve_clone_voice_ref(norm_lang)

    if ref_wav is not None:
        ref_key = f"{ref_wav}:{CHATTERBOX_EXAGGERATION:.2f}"
        if _CHATTERBOX_CACHE.get("prepared_ref") != ref_key:
            print(f"🎙️ Preparing Chatterbox v2 clone voice conditionals ({norm_lang.upper()}): {ref_wav.name}", flush=True)
            model.prepare_conditionals(str(ref_wav), exaggeration=CHATTERBOX_EXAGGERATION)
            _CHATTERBOX_CACHE["prepared_ref"] = ref_key
        clone_mode = f"CLONED ({ref_wav.name})"
    else:
        # Ensure we don't accidentally keep a previous layer's clone voice conditionals
        if _CHATTERBOX_CACHE.get("prepared_ref") is not None:
            try:
                model.conds = None
            except Exception:
                pass
            _CHATTERBOX_CACHE["prepared_ref"] = None
        print(
            f"ℹ️ No clone reference voice found for [{norm_lang.upper()}] "
            "(set CLONE_VOICE_B64 / CLONE_VOICE_{HI|EN}_B64 or voices/clone_ref.wav) — using Chatterbox v2 default voice.",
            flush=True,
        )
        clone_mode = "DEFAULT"

    valid_lines = [ln for ln in lines if str(ln.voice or "").strip()]
    if not valid_lines:
        raise RuntimeError("No non-empty story lines provided for Chatterbox v2 synthesis.")

    gap_samples = int(sr * 0.06)
    gap_bytes = b"\x00\x00" * gap_samples
    all_pcm = bytearray()
    timings: List[Dict[str, Any]] = []
    cursor_samples = 0
    t_start = time.time()

    print(
        f"🎙️ Chatterbox v2 [{norm_lang.upper()} | {clone_mode} | device={device}]: "
        f"synthesizing {len(valid_lines)} lines (exag={CHATTERBOX_EXAGGERATION}, cfg={CHATTERBOX_CFG_WEIGHT}, temp={CHATTERBOX_TEMPERATURE})...",
        flush=True,
    )

    for idx, ln in enumerate(valid_lines):
        txt = ln.voice.strip()
        wav_tensor = model.generate(
            text=txt,
            language_id=norm_lang,
            exaggeration=CHATTERBOX_EXAGGERATION,
            cfg_weight=CHATTERBOX_CFG_WEIGHT,
            temperature=CHATTERBOX_TEMPERATURE,
            repetition_penalty=CHATTERBOX_REPETITION_PENALTY,
        )
        wav = _trim_silence_float(_extract_wav_array(wav_tensor), sr=sr)
        if wav.size == 0:
            continue
        pcm_bytes = _float_to_pcm16_bytes(wav)
        n_samples = len(pcm_bytes) // 2
        t0 = cursor_samples / sr
        t1 = (cursor_samples + n_samples) / sr
        timings.append({
            "index": len(timings),
            "caption": ln.caption,
            "start": t0,
            "end": t1,
        })
        all_pcm.extend(pcm_bytes)
        cursor_samples += n_samples
        if idx < len(valid_lines) - 1:
            all_pcm.extend(gap_bytes)
            cursor_samples += gap_samples
        if (idx + 1) % 5 == 0 or (idx + 1) == len(valid_lines):
            print(
                f"  [Chatterbox v2 {norm_lang.upper()}] {idx + 1}/{len(valid_lines)} lines "
                f"({time.time() - t_start:.1f}s elapsed | audio={cursor_samples / sr:.1f}s)",
                flush=True,
            )

    if not timings:
        raise RuntimeError("Chatterbox v2 produced empty audio.")

    raw_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(all_pcm))

    meta_out = {
        "sample_rate": sr,
        "duration_sec": cursor_samples / sr,
        "timings": timings,
        "clone_mode": clone_mode,
    }
    timings_json.write_text(json.dumps(meta_out, ensure_ascii=False), encoding="utf-8")
    return meta_out


def _trim_silence_float(wav: Any, sr: int, thresh: float = 0.008, pad_ms: int = 35) -> Any:
    import numpy as np

    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return arr
    idx = np.where(np.abs(arr) >= thresh)[0]
    if idx.size == 0:
        return np.zeros(0, dtype=np.float32)
    pad = int(sr * pad_ms / 1000)
    s = max(0, int(idx[0]) - pad)
    e = min(arr.size, int(idx[-1]) + pad + 1)
    return arr[s:e]


def _float_to_pcm16_bytes(wav: Any) -> bytes:
    import numpy as np

    arr = np.clip(np.asarray(wav, dtype=np.float32).reshape(-1), -1.0, 1.0)
    pcm = (arr * 32767.0).astype("<i2")
    return pcm.tobytes()


def _load_omnivoice_cached() -> Tuple[Any, int, str]:
    import torch
    from omnivoice import OmniVoice

    model_dir = stage_omnivoice_fast_dir()
    if model_dir is None:
        raise FileNotFoundError(
            "OmniVoice offline weights not found. Attach Kaggle dataset sonuji12345/tts-offline-models or set OMNIVOICE_MODEL_DIR."
        )
    model_key = str(model_dir)
    cached = _OMNIVOICE_CACHE.get("instance")
    if cached and _OMNIVOICE_CACHE.get("model_dir") == model_key:
        return cached, int(_OMNIVOICE_CACHE["sr"]), str(_OMNIVOICE_CACHE["device"])

    cpu_threads = max(1, os.cpu_count() or 4)
    os.environ.setdefault("OMP_NUM_THREADS", str(cpu_threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(cpu_threads))

    use_cuda = torch.cuda.is_available()
    device = "cuda:0" if use_cuda else "cpu"
    dtype = torch.float16 if use_cuda else torch.float32
    if not use_cuda:
        torch.set_num_threads(cpu_threads)

    t0 = time.time()
    print(f"Loading OmniVoice ({model_dir}) on {device} (threads={cpu_threads})...", flush=True)
    try:
        model = OmniVoice.from_pretrained(model_key, device_map=device, dtype=dtype, load_asr=False)
    except TypeError:
        model = OmniVoice.from_pretrained(model_key, device_map=device, dtype=dtype)
    sr = int(getattr(model, "sampling_rate", None) or getattr(model, "sample_rate", None) or 24000)

    _OMNIVOICE_CACHE["instance"] = model
    _OMNIVOICE_CACHE["sr"] = sr
    _OMNIVOICE_CACHE["device"] = device
    _OMNIVOICE_CACHE["model_dir"] = model_key
    print(f"✓ OmniVoice ready in {time.time() - t0:.1f}s (sr={sr}Hz, device={device})", flush=True)
    return model, sr, device


def _extract_wav_array(raw_item: Any) -> Any:
    import numpy as np
    import torch

    if isinstance(raw_item, torch.Tensor):
        arr = raw_item.detach().cpu().float().numpy()
    else:
        arr = np.asarray(raw_item, dtype=np.float32)
    return np.squeeze(arr).astype(np.float32)


def _synthesize_with_omnivoice(
    lines: List[StoryLine],
    norm_lang: str,
    raw_wav: Path,
    timings_json: Path,
    speed: Optional[float] = None,
) -> Dict[str, Any]:
    """Synthesize story lines via OmniVoice CPU/GPU with locked narrator prompt and exact line timings."""
    import torch

    model, sr, device = _load_omnivoice_cached()
    is_gpu = device.startswith("cuda")
    num_step = int(os.environ.get("OMNIVOICE_STEPS") or (25 if is_gpu else OMNIVOICE_CPU_NUM_STEP))
    batch_size = max(1, 4 if is_gpu else OMNIVOICE_CPU_BATCH)
    eff_speed = float(speed) if speed is not None else (1.05 if norm_lang == "hi" else 1.04)
    instruct = OMNIVOICE_INSTRUCT[norm_lang]

    valid_indices = [i for i, ln in enumerate(lines) if str(ln.voice or "").strip()]
    if not valid_indices:
        raise RuntimeError("No non-empty story lines provided for OmniVoice synthesis.")

    # Pick first substantive line (>=4 words if available) as voice anchor so narrator stays 100% consistent
    anchor_idx = next((i for i in valid_indices if len(lines[i].voice.split()) >= 4), valid_indices[0])
    anchor_text = lines[anchor_idx].voice.strip()

    t_start = time.time()
    wavs_by_idx: Dict[int, Any] = {}
    anchor_prompt = None

    anchor_out = model.generate(
        text=anchor_text,
        language=norm_lang,
        instruct=instruct,
        speed=eff_speed,
        num_step=num_step,
        denoise=True,
    )
    anchor_wav = _trim_silence_float(_extract_wav_array(anchor_out[0]), sr=sr)
    wavs_by_idx[anchor_idx] = anchor_wav

    if anchor_wav.size >= int(sr * 0.45):
        try:
            anchor_tensor = torch.from_numpy(anchor_wav).unsqueeze(0)
            anchor_prompt = model.create_voice_clone_prompt(
                ref_audio=(anchor_tensor, sr),
                ref_text=anchor_text,
                preprocess_prompt=True,
            )
        except Exception as anchor_err:
            print(f"  [OmniVoice] Anchor prompt fallback to instruct: {anchor_err}", flush=True)
            anchor_prompt = None

    remaining = [i for i in valid_indices if i != anchor_idx]
    remaining.sort(key=lambda idx: len(lines[idx].voice.strip()))

    done_count = 1
    for start in range(0, len(remaining), batch_size):
        batch_ids = remaining[start : start + batch_size]
        batch_texts = [lines[i].voice.strip() for i in batch_ids]
        kwargs: Dict[str, Any] = {
            "text": batch_texts,
            "language": [norm_lang] * len(batch_ids),
            "speed": [eff_speed] * len(batch_ids),
            "num_step": num_step,
            "denoise": True,
        }
        if anchor_prompt is not None:
            kwargs["voice_clone_prompt"] = [anchor_prompt] * len(batch_ids)
        else:
            kwargs["instruct"] = [instruct] * len(batch_ids)

        batch_audios = model.generate(**kwargs)
        for idx, raw_item in zip(batch_ids, batch_audios):
            wavs_by_idx[idx] = _trim_silence_float(_extract_wav_array(raw_item), sr=sr)
        done_count += len(batch_ids)
        print(
            f"  [OmniVoice CPU] {done_count}/{len(valid_indices)} lines ({time.time() - t_start:.1f}s, step={num_step})",
            flush=True,
        )

    gap_samples = int(sr * 0.055)
    gap_bytes = b"\x00\x00" * gap_samples
    all_pcm = bytearray()
    timings: List[Dict[str, Any]] = []
    cursor_samples = 0

    for order_pos, orig_idx in enumerate(valid_indices):
        wav = wavs_by_idx.get(orig_idx)
        if wav is None or wav.size == 0:
            continue
        pcm_bytes = _float_to_pcm16_bytes(wav)
        n_samples = len(pcm_bytes) // 2
        t0 = cursor_samples / sr
        t1 = (cursor_samples + n_samples) / sr
        timings.append({
            "index": len(timings),
            "caption": lines[orig_idx].caption,
            "start": t0,
            "end": t1,
        })
        all_pcm.extend(pcm_bytes)
        cursor_samples += n_samples
        if order_pos < len(valid_indices) - 1:
            all_pcm.extend(gap_bytes)
            cursor_samples += gap_samples

    raw_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(all_pcm))

    meta_out = {
        "sample_rate": sr,
        "duration_sec": cursor_samples / sr,
        "timings": timings,
    }
    timings_json.write_text(json.dumps(meta_out, ensure_ascii=False), encoding="utf-8")
    return meta_out


def synthesize_story_audio_and_captions(
    lines: List[StoryLine],
    out_dir: Path,
    lang: str = "hi",
    length_scale: Optional[float] = None,
    backend: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Synthesize all story sentences via OmniVoice (CPU/GPU) or Piper TTS fallback, master audio,
    cap safely below TARGET_MAX_SEC (~176s) without desyncing, and build 1-2 word Pop Captions (.ass).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    norm_lang = "en" if str(lang).lower().startswith("en") else "hi"
    chosen_backend = resolve_tts_backend(backend)

    raw_wav = out_dir / "voice_raw.wav"
    master_wav = out_dir / "voice_master.wav"
    timings_json = out_dir / "timings.json"
    ass_path = out_dir / "captions.ass"

    if chosen_backend == "chatterbox":
        try:
            meta = _synthesize_with_chatterbox_v2(
                lines=lines,
                norm_lang=norm_lang,
                raw_wav=raw_wav,
                timings_json=timings_json,
            )
        except Exception as cb_exc:
            print(f"⚠️ Chatterbox v2 failed ({cb_exc}) — falling back to Piper Male TTS so upload never drops!", flush=True)
            chosen_backend = "piper"
            model_path = ensure_piper_voice(norm_lang)
            scale = length_scale if length_scale is not None else (0.85 if norm_lang == "hi" else 0.95)
            piper_py = resolve_piper_python()
            job_payload = {
                "model_path": str(model_path),
                "length_scale": scale,
                "gap_sec": 0.055,
                "lines": [{"voice": l.voice, "caption": l.caption} for l in lines],
                "out_wav": str(raw_wav),
                "out_json": str(timings_json),
            }
            with tempfile.TemporaryDirectory(prefix="piper_job_") as td:
                td_p = Path(td)
                job_file = td_p / "job.json"
                worker_file = td_p / "worker.py"
                job_file.write_text(json.dumps(job_payload, ensure_ascii=False), encoding="utf-8")
                worker_file.write_text(_PIPER_WORKER_CODE, encoding="utf-8")
                proc = subprocess.run(
                    [str(piper_py), str(worker_file), str(job_file)],
                    capture_output=True, text=True, check=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Piper fallback failed:\n{proc.stderr[-1200:]}")
            meta = json.loads(timings_json.read_text(encoding="utf-8"))
    elif chosen_backend == "omnivoice":
        meta = _synthesize_with_omnivoice(
            lines=lines,
            norm_lang=norm_lang,
            raw_wav=raw_wav,
            timings_json=timings_json,
        )
    else:
        model_path = ensure_piper_voice(norm_lang)

        scale = length_scale if length_scale is not None else (0.85 if norm_lang == "hi" else 0.95)
        piper_py = resolve_piper_python()

        job_payload = {
            "model_path": str(model_path),
            "length_scale": scale,
            "gap_sec": 0.055,
            "lines": [{"voice": l.voice, "caption": l.caption} for l in lines],
            "out_wav": str(raw_wav),
            "out_json": str(timings_json),
        }

        with tempfile.TemporaryDirectory(prefix="piper_job_") as td:
            td_p = Path(td)
            job_file = td_p / "job.json"
            worker_file = td_p / "worker.py"
            job_file.write_text(json.dumps(job_payload, ensure_ascii=False), encoding="utf-8")
            worker_file.write_text(_PIPER_WORKER_CODE, encoding="utf-8")
            proc = subprocess.run(
                [str(piper_py), str(worker_file), str(job_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Piper synthesis failed:\n{proc.stderr[-1200:]}")

        meta = json.loads(timings_json.read_text(encoding="utf-8"))

    raw_dur = float(meta["duration_sec"])
    timings = list(meta["timings"])

    # Auto-pace safely inside YouTube 3-min Shorts limit (<= 178s) while keeping 100% locked caption sync
    tempo = 1.0
    if raw_dur > TARGET_MAX_SEC:
        tempo = min(1.85, max(1.01, raw_dur / (TARGET_MAX_SEC - 2.0)))
        for t in timings:
            t["start"] = t["start"] / tempo
            t["end"] = t["end"] / tempo

    af_chain = "highpass=f=80,acompressor=threshold=-18dB:ratio=2.5:attack=5:release=60,loudnorm=I=-15:TP=-1.5:LRA=7"
    if tempo > 1.005:
        af_chain = f"atempo={tempo:.5f}," + af_chain

    ff_proc = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_wav),
            "-af", af_chain,
            "-ar", "44100", "-ac", "2",
            str(master_wav),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if ff_proc.returncode != 0:
        raise RuntimeError(f"Audio mastering failed:\n{ff_proc.stderr[-1000:]}")

    with wave.open(str(master_wav), "rb") as wf:
        final_dur = wf.getnframes() / float(wf.getframerate())

    # Font name matching Poppins-ExtraBold internal family or Arial fallback
    font_file = resolve_font_path()
    font_family = "Poppins" if "Poppins" in font_file.name else "Arial Black"
    build_pop_captions_ass(timings, ass_path, font_name=font_family)

    return {
        "audio_path": master_wav,
        "ass_path": ass_path,
        "font_dir": font_file.parent,
        "duration_sec": final_dur,
        "tempo_applied": tempo,
        "line_count": len(timings),
        "backend": chosen_backend,
    }
