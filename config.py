"""Configuration for USA-Automation (3-Min Satisfying Story Shorts Pipeline)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Dict

BASE_DIR = Path(__file__).resolve().parent
CHANNELS_DIR = BASE_DIR / "channels"
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
WORK_DIR = BASE_DIR / "work"
OUT_DIR = BASE_DIR / "out"

SATISFYING_CHANNELS_FILE = CHANNELS_DIR / "satisfying_channels.json"
CLIP_HISTORY_FILE = CHANNELS_DIR / "clip_history.json"
STORY_HISTORY_FILE = CHANNELS_DIR / "story_history.json"

PEXELS_CONFIG_FILE = BASE_DIR / "pexels_config.json"
PIXABAY_CONFIG_FILE = BASE_DIR / "pixabay_config.json"
GEMINI_CONFIG_FILE = BASE_DIR / "gemini_config.json"
PARENT_GEMINI_CONFIG_FILE = BASE_DIR.parent / "gemini_config.json"
GMAIL_CONFIG_FILE = BASE_DIR / "gmail_config.json"
PARENT_GMAIL_CONFIG_FILE = BASE_DIR.parent / "gmail_config.json"
TOKEN_FILE = BASE_DIR / "token.json"

GEMINI_VIDEO_MODEL = "gemini-2.5-flash"
GEMINI_GENERATE_URL_TPL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Video rendering specs (2:40-2:55 viral 3-minute 9:16 Shorts)
OUT_W = 1080
OUT_H = 1920
FPS = 30
MIN_SOURCE_CLIP_SEC = 5.0
PREFERRED_CLIP_SEC = 30.0
MAX_SOURCE_CLIP_SEC = 185.0
CLIP_SPEED = 1.90  # Video clips ONLY (Piper TTS narration audio untouched!)
ALLOW_API_CLIPS = False
TARGET_MIN_SEC = 160.0
TARGET_MAX_SEC = 178.0

# Dual-Layer Channel Schedule Slots
INDIA_STANDARD_SLOTS = ((12, 30), (20, 0))  # 12:30 PM IST & 08:00 PM IST
USA_STANDARD_SLOTS = ((9, 0), (18, 0))      # 09:00 AM ET & 06:00 PM ET
TOKEN_HI_ENV = "YOUTUBE_TOKEN_HI_JSON"
TOKEN_EN_ENV = "YOUTUBE_TOKEN_EN_JSON"
DEFAULT_TOKEN_ENV = "YOUTUBE_TOKEN_JSON"

# Offline Kaggle OmniVoice & Wheels Configuration
OMNIVOICE_DATASET_SLUG = "sonuji12345/tts-offline-models"
OFFLINE_WHEELS_DATASET_SLUG = "sonuji12345/usa-automation-offline-wheels"
OMNIVOICE_FAST_DIR = Path("/tmp/OmniVoice_fast")
OMNIVOICE_CPU_NUM_STEP = max(8, int(os.environ.get("OMNIVOICE_STEPS") or "16"))
OMNIVOICE_CPU_BATCH = max(1, int(os.environ.get("OMNIVOICE_CPU_BATCH") or "2"))
OMNIVOICE_INSTRUCT: Dict[str, str] = {
    "hi": "male, young adult, moderate pitch",
    "en": "male, young adult, american accent, moderate pitch",
}
DEFAULT_TTS_BACKEND = os.environ.get("USA_TTS_BACKEND", "chatterbox").strip().lower() or "chatterbox"

# Chatterbox Multilingual v2 Voice-Cloning Config (hi + en)
CHATTERBOX_T3_MODEL = os.environ.get("CHATTERBOX_T3_MODEL", "v2").strip().lower() or "v2"
CHATTERBOX_EXAGGERATION = float(os.environ.get("CHATTERBOX_EXAGGERATION") or "0.58")
CHATTERBOX_CFG_WEIGHT = float(os.environ.get("CHATTERBOX_CFG_WEIGHT") or "0.45")
CHATTERBOX_TEMPERATURE = float(os.environ.get("CHATTERBOX_TEMPERATURE") or "0.78")
CHATTERBOX_REPETITION_PENALTY = float(os.environ.get("CHATTERBOX_REPETITION_PENALTY") or "1.2")
CHATTERBOX_MAX_REF_SEC = float(os.environ.get("CHATTERBOX_MAX_REF_SEC") or "20.0")

# Optional clone voice reference sources (GitHub Secrets stay private even on PUBLIC repo!)
CLONE_VOICE_ENV_B64 = {
    "hi": ("CLONE_VOICE_HI_B64", "CLONE_VOICE_B64"),
    "en": ("CLONE_VOICE_EN_B64", "CLONE_VOICE_B64"),
}
CLONE_VOICE_ENV_URL = {
    "hi": ("CLONE_VOICE_HI_URL", "CLONE_VOICE_URL"),
    "en": ("CLONE_VOICE_EN_URL", "CLONE_VOICE_URL"),
}


def resolve_clone_voice_ref(norm_lang: str) -> Path | None:
    """
    Locate & normalize the user's clone reference voice to clean mono 24kHz WAV.
    Priority:
      1) Private env secret CLONE_VOICE_{HI|EN}_B64 or CLONE_VOICE_B64
      2) Direct URL env CLONE_VOICE_{HI|EN}_URL or CLONE_VOICE_URL
      3) Local file voices/clone_ref_{hi|en}.{wav,mp3,m4a,ogg,flac,webm} or voices/clone_ref.*
    Returns clean WAV Path or None if not provided yet.
    """
    import base64
    import subprocess
    import requests

    lk = "en" if str(norm_lang).lower().startswith("en") else "hi"
    out_dir = Path("/tmp/chatterbox_refs")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        out_dir = BASE_DIR / "voices" / "_prepared"
        out_dir.mkdir(parents=True, exist_ok=True)

    clean_wav = out_dir / f"clone_ref_{lk}_24k.wav"
    if clean_wav.exists() and clean_wav.stat().st_size > 16_000:
        return clean_wav

    raw_src: Path | None = None

    # 1) Base64 private secret
    for env_name in CLONE_VOICE_ENV_B64[lk]:
        b64 = os.environ.get(env_name, "").strip()
        if b64:
            blob = base64.b64decode("".join(b64.split()))
            if len(blob) > 1000:
                raw_src = out_dir / f"raw_{lk}_secret.bin"
                raw_src.write_bytes(blob)
                break

    # 2) Direct download URL
    if raw_src is None:
        for env_name in CLONE_VOICE_ENV_URL[lk]:
            url = os.environ.get(env_name, "").strip()
            if url.startswith(("http://", "https://")):
                r = requests.get(url, timeout=60)
                r.raise_for_status()
                if len(r.content) > 1000:
                    raw_src = out_dir / f"raw_{lk}_url.bin"
                    raw_src.write_bytes(r.content)
                    break

    # 3) Local file inside voices/
    if raw_src is None:
        stems = (f"clone_ref_{lk}", "clone_ref")
        exts = (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm")
        for stem in stems:
            for ext in exts:
                cand = LOCAL_VOICES_DIR / f"{stem}{ext}"
                if cand.exists() and cand.stat().st_size > 1000:
                    raw_src = cand
                    break
            if raw_src is not None:
                break

    if raw_src is None:
        return None

    # Normalize cleanly to mono 24kHz PCM WAV (ideal for Chatterbox Multilingual v2 speaker encoder)
    ff = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_src),
            "-t", f"{CHATTERBOX_MAX_REF_SEC:.1f}",
            "-af", "silenceremove=start_periods=1:start_threshold=-40dB,highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=7",
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
            str(clean_wav),
        ],
        capture_output=True, text=True, check=False,
    )
    if ff.returncode != 0 or not clean_wav.exists() or clean_wav.stat().st_size < 16_000:
        # Simpler fallback without silenceremove in case clip is short/quiet
        ff2 = subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_src),
                "-t", f"{CHATTERBOX_MAX_REF_SEC:.1f}",
                "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
                str(clean_wav),
            ],
            capture_output=True, text=True, check=False,
        )
        if ff2.returncode != 0 or not clean_wav.exists() or clean_wav.stat().st_size < 8_000:
            clean_wav.unlink(missing_ok=True)
            return None
    return clean_wav

# Piper TTS & Whisper paths (local PC install + portable fallback)
DEFAULT_PIPER_PYTHON = Path(r"C:\Video Edit\.venv\Scripts\python.exe")
DEFAULT_PIPER_EXE = Path(r"C:\Video Edit\.venv\Scripts\piper.exe")
LOCAL_VOICES_DIR = BASE_DIR / "voices"
PC_VOICES_DIR = Path(r"C:\Video Edit\voices")

VOICE_MODELS: Dict[str, str] = {
    "hi": "hi_IN-rohan-medium.onnx",
    "en": "en_US-ryan-high.onnx",
}

VOICE_MODEL_URLS: Dict[str, tuple[str, str]] = {
    "en_US-ryan-high.onnx": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/en_US-ryan-high.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/en_US-ryan-high.onnx.json",
    ),
    "hi_IN-rohan-medium.onnx": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/rohan/medium/hi_IN-rohan-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/rohan/medium/hi_IN-rohan-medium.onnx.json",
    ),
}


def resolve_voices_dir() -> Path:
    for d in (LOCAL_VOICES_DIR, PC_VOICES_DIR):
        if d.exists():
            return d
    LOCAL_VOICES_DIR.mkdir(parents=True, exist_ok=True)
    return LOCAL_VOICES_DIR


def ensure_piper_voice(norm_lang: str) -> Path:
    """Locate the male Piper ONNX voice model locally or download it from HuggingFace."""
    import requests

    model_name = VOICE_MODELS["en" if str(norm_lang).lower().startswith("en") else "hi"]
    for cand_dir in (LOCAL_VOICES_DIR, PC_VOICES_DIR, Path("/tmp/piper_voices")):
        cand = cand_dir / model_name
        cfg = Path(str(cand) + ".json")
        if cand.exists() and cand.stat().st_size > 1_000_000 and cfg.exists() and cfg.stat().st_size > 100:
            return cand

    urls = VOICE_MODEL_URLS.get(model_name)
    if not urls:
        raise FileNotFoundError(f"Piper voice model not found and no download URL configured: {model_name}")

    target_dir = LOCAL_VOICES_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        target_dir = Path("/tmp/piper_voices")
        target_dir.mkdir(parents=True, exist_ok=True)

    onnx_path = target_dir / model_name
    json_path = Path(str(onnx_path) + ".json")
    for url, dst in ((urls[1], json_path), (urls[0], onnx_path)):
        if dst.exists() and dst.stat().st_size > 100:
            continue
        print(f"Downloading Piper male voice asset: {dst.name}...", flush=True)
        tmp_dst = Path(str(dst) + ".part")
        with requests.get(url, stream=True, timeout=180) as r:
            r.raise_for_status()
            with open(tmp_dst, "wb") as f:
                for chunk in r.iter_content(chunk_size=262144):
                    if chunk:
                        f.write(chunk)
        tmp_dst.replace(dst)
    return onnx_path


def resolve_piper_python() -> Path:
    if DEFAULT_PIPER_PYTHON.exists():
        return DEFAULT_PIPER_PYTHON
    return Path(os.environ.get("PYTHON_EXECUTABLE") or shutil.which("python") or "python")


def resolve_piper_exe() -> Path:
    if DEFAULT_PIPER_EXE.exists():
        return DEFAULT_PIPER_EXE
    found = shutil.which("piper")
    return Path(found) if found else DEFAULT_PIPER_EXE


def resolve_omnivoice_model_dir() -> Path | None:
    """Locate OmniVoice pretrained weights on local machine or mounted Kaggle datasets."""
    env_dir = os.environ.get("OMNIVOICE_MODEL_DIR", "").strip()
    candidates = [
        Path(env_dir) if env_dir else None,
        OMNIVOICE_FAST_DIR,
        Path("/kaggle/input/tts-offline-models/pretrained_models/OmniVoice"),
        Path("/kaggle/input/datasets/sonuji12345/tts-offline-models/pretrained_models/OmniVoice"),
        Path("/kaggle/input/tts-offline-models/OmniVoice"),
        BASE_DIR / "_kaggle_ref" / "pretrained_models" / "OmniVoice",
    ]
    for cand in candidates:
        if cand and (cand / "model.safetensors").exists() and (cand / "config.json").exists():
            return cand

    kaggle_input = Path("/kaggle/input")
    if kaggle_input.exists():
        for root, _, files in os.walk(kaggle_input):
            if "model.safetensors" in files and "config.json" in files and "omnivoice" in root.lower():
                return Path(root)
    return None


def stage_omnivoice_fast_dir() -> Path | None:
    """Copy OmniVoice weights once from slow Kaggle FUSE mount to local NVMe /tmp."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    model_dir = resolve_omnivoice_model_dir()
    if model_dir is None:
        return None

    if str(model_dir).startswith("/kaggle/input"):
        target = OMNIVOICE_FAST_DIR
        target_weights = target / "model.safetensors"
        if not (target_weights.exists() and target_weights.stat().st_size > 1024 * 1024):
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(model_dir, target)
        tok_sub = target / "audio_tokenizer"
        if not tok_sub.is_dir():
            for root, dirs, _ in os.walk("/kaggle/input"):
                if "audio_tokenizer" in dirs:
                    shutil.copytree(Path(root) / "audio_tokenizer", tok_sub)
                    break
        os.environ["OMNIVOICE_MODEL_DIR"] = str(target)
        return target

    os.environ["OMNIVOICE_MODEL_DIR"] = str(model_dir)
    return model_dir


def resolve_font_path() -> Path:
    candidates = [
        FONTS_DIR / "Poppins-ExtraBold.ttf",
        BASE_DIR.parent / "assets" / "fonts" / "Poppins-ExtraBold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError("Missing Poppins-ExtraBold.ttf / DejaVuSans-Bold.ttf / arialbd.ttf")


def _read_dotenv(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def load_gemini_api_key() -> str:
    for env_k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(env_k, "").strip()
        if val and "REPLACE" not in val:
            return val
    for env_f in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
        em = _read_dotenv(env_f)
        for env_k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            val = str(em.get(env_k) or "").strip()
            if val and "REPLACE" not in val:
                return val
    for cfg in (GEMINI_CONFIG_FILE, PARENT_GEMINI_CONFIG_FILE):
        if cfg.exists():
            data = json.loads(cfg.read_text(encoding="utf-8"))
            for fk in ("api_key", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
                val = str(data.get(fk) or "").strip()
                if val and "REPLACE" not in val:
                    return val
    raise RuntimeError("Missing GEMINI_API_KEY (set in USA-Automation/gemini_config.json or env).")


def load_pexels_api_key() -> str:
    val = os.environ.get("PEXELS_API_KEY", "").strip()
    if val:
        return val
    em = _read_dotenv(BASE_DIR / ".env")
    if em.get("PEXELS_API_KEY"):
        return em["PEXELS_API_KEY"].strip()
    if PEXELS_CONFIG_FILE.exists():
        data = json.loads(PEXELS_CONFIG_FILE.read_text(encoding="utf-8"))
        val = str(data.get("api_key") or data.get("PEXELS_API_KEY") or "").strip()
        if val:
            return val
    return ""


def load_pixabay_api_key() -> str:
    val = os.environ.get("PIXABAY_API_KEY", "").strip()
    if val:
        return val
    if PIXABAY_CONFIG_FILE.exists():
        data = json.loads(PIXABAY_CONFIG_FILE.read_text(encoding="utf-8"))
        val = str(data.get("api_key") or data.get("PIXABAY_API_KEY") or "").strip()
        if val:
            return val
    return ""
