"""
Push & Trigger the Private USA-Automation OmniVoice Shorts Notebook on Kaggle (CPU Mode)
========================================================================================
Packages USA-Automation cleanly, injects runtime secrets in-memory, attaches the
offline OmniVoice model dataset + offline wheels dataset, and pushes to Kaggle CPU.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import (
    DEFAULT_TTS_BACKEND,
    GMAIL_CONFIG_FILE,
    OFFLINE_WHEELS_DATASET_SLUG,
    OMNIVOICE_CPU_BATCH,
    OMNIVOICE_CPU_NUM_STEP,
    OMNIVOICE_DATASET_SLUG,
    PARENT_GMAIL_CONFIG_FILE,
    TOKEN_FILE,
    load_gemini_api_key,
)

NOTEBOOK_TEMPLATE = ROOT / "kaggle_runner.ipynb"
DEFAULT_SLUG = "usa-satisfying-story-shorts-omnivoice"
DEFAULT_TITLE = "USA Satisfying Story Shorts OmniVoice"
KAGGLE_PY313_DOCKER = "gcr.io/kaggle-images/python@sha256:7de5e1496c568335455c8bb1f86f5c36f0591e87e92e9aa9f0eefcd07f227c66"


def _resolve_kaggle_creds() -> Dict[str, str]:
    user = os.environ.get("USA_KAGGLE_USERNAME", "").strip() or os.environ.get("KAGGLE_USERNAME", "").strip()
    key = os.environ.get("USA_KAGGLE_KEY", "").strip() or os.environ.get("KAGGLE_KEY", "").strip()
    for cand in (ROOT / "kaggle.json", ROOT.parent / "kaggle.json"):
        if (not user or not key) and cand.exists():
            data = json.loads(cand.read_text(encoding="utf-8"))
            user = user or str(data.get("username", "")).strip()
            key = key or str(data.get("key", "")).strip()
    if not user or not key:
        raise RuntimeError("Missing KAGGLE_USERNAME / KAGGLE_KEY (set env vars or kaggle.json).")
    return {"username": user, "key": key}


def _find_kaggle_cli() -> str:
    found = shutil.which("kaggle")
    if found:
        return found
    venv_cand = Path(sys.executable).with_name("kaggle.exe" if os.name == "nt" else "kaggle")
    if venv_cand.exists():
        return str(venv_cand)
    tools_cand = Path(r"C:\Users\Builder07\.gemini\antigravity\scratch\tools\python\Scripts\kaggle.exe")
    if tools_cand.exists():
        return str(tools_cand)
    raise RuntimeError("kaggle CLI executable not found.")


def _collect_runtime_env(
    langs: List[str],
    tts_backend: str,
    steps: int,
    batch: int,
    count: int = 1,
    privacy: str = "none",
    niche: str | None = None,
) -> Dict[str, str]:
    payload: Dict[str, str] = {
        "GEMINI_API_KEY": load_gemini_api_key(),
        "USA_LANGS": ",".join(langs),
        "USA_TTS_BACKEND": tts_backend,
        "USA_COUNT": str(max(1, int(count))),
        "USA_PRIVACY": (privacy or "none").strip().lower(),
        "OMNIVOICE_STEPS": str(steps),
        "OMNIVOICE_CPU_BATCH": str(batch),
    }
    if niche:
        payload["USA_NICHE"] = niche.strip()

    yt_api = os.environ.get("YT_API_KEY", "").strip()
    if yt_api:
        payload["YT_API_KEY"] = yt_api

    tok_val = os.environ.get("YOUTUBE_TOKEN_JSON", "").strip()
    if not tok_val and TOKEN_FILE.exists():
        tok_val = TOKEN_FILE.read_text(encoding="utf-8").strip()
    if tok_val:
        payload["YOUTUBE_TOKEN_JSON"] = tok_val

    gmail_user = os.environ.get("GMAIL_USER", "").strip()
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    notify_to = os.environ.get("NOTIFY_TO_EMAIL", "").strip()
    for g_cfg in (GMAIL_CONFIG_FILE, PARENT_GMAIL_CONFIG_FILE):
        if (not gmail_user or not gmail_pass) and g_cfg.exists():
            gdata = json.loads(g_cfg.read_text(encoding="utf-8"))
            gmail_user = gmail_user or str(gdata.get("gmail_user", "")).strip()
            gmail_pass = gmail_pass or str(gdata.get("gmail_app_password", "")).strip()
            notify_to = notify_to or str(gdata.get("notify_to_email", "")).strip()
    if gmail_user and gmail_pass:
        payload["GMAIL_USER"] = gmail_user
        payload["GMAIL_APP_PASSWORD"] = gmail_pass.replace(" ", "")
        payload["NOTIFY_TO_EMAIL"] = notify_to or gmail_user

    return payload


def _build_app_bundle_b64() -> str:
    """Pack ONLY clean code + channels + Poppins font into a small base64 tarball (no creds/videos)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for py in sorted(ROOT.glob("*.py")):
            tf.add(py, arcname=py.name)
        ch_file = ROOT / "channels" / "satisfying_channels.json"
        if ch_file.exists():
            tf.add(ch_file, arcname="channels/satisfying_channels.json")
        font_file = ROOT / "assets" / "fonts" / "Poppins-ExtraBold.ttf"
        if font_file.exists():
            tf.add(font_file, arcname="assets/fonts/Poppins-ExtraBold.ttf")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _build_notebook(runtime_env: Dict[str, str], app_bundle_b64: str) -> dict:
    nb = json.loads(NOTEBOOK_TEMPLATE.read_text(encoding="utf-8"))
    env_b64 = base64.b64encode(json.dumps(runtime_env).encode("utf-8")).decode("ascii")
    inject_block = (
        "# Injected ephemerally into private Kaggle kernel by push_to_kaggle_usa.py\n"
        f"_RUNTIME_ENV_B64 = {env_b64!r}\n"
        f"_APP_BUNDLE_B64 = {app_bundle_b64!r}\n\n"
    )
    for cell in nb.get("cells", []):
        if cell.get("cell_type") == "code":
            cell["source"] = [inject_block] + list(cell.get("source", []))
            break
    return nb


def push_and_run_kaggle_usa(
    langs: List[str],
    tts_backend: str = "omnivoice",
    steps: int = OMNIVOICE_CPU_NUM_STEP,
    batch: int = OMNIVOICE_CPU_BATCH,
    count: int = 1,
    privacy: str = "none",
    niche: str | None = None,
    wait: bool = True,
    timeout_minutes: int = 90,
    download_dir: Path | None = None,
    slug: str = DEFAULT_SLUG,
) -> str:
    creds = _resolve_kaggle_creds()
    kaggle_exe = _find_kaggle_cli()
    runtime_env = _collect_runtime_env(
        langs=langs,
        tts_backend=tts_backend,
        steps=steps,
        batch=batch,
        count=count,
        privacy=privacy,
        niche=niche,
    )
    bundle_b64 = _build_app_bundle_b64()
    nb_obj = _build_notebook(runtime_env, bundle_b64)
    kernel_ref = f"{creds['username']}/{slug}"

    with tempfile.TemporaryDirectory(prefix="kaggle_usa_push_") as cfg_dir:
        Path(cfg_dir, "kaggle.json").write_text(json.dumps(creds), encoding="utf-8")
        sub_env = {**os.environ, "KAGGLE_CONFIG_DIR": cfg_dir}
        build_dir = Path(tempfile.mkdtemp(prefix="usa_kaggle_build_"))
        try:
            nb_name = f"{slug}.ipynb"
            (build_dir / nb_name).write_text(json.dumps(nb_obj, indent=1), encoding="utf-8")
            meta = {
                "id": kernel_ref,
                "title": DEFAULT_TITLE,
                "code_file": nb_name,
                "language": "python",
                "kernel_type": "notebook",
                "is_private": True,
                "enable_gpu": False,
                "enable_tpu": False,
                "enable_internet": True,
                "keywords": [],
                "dataset_sources": [
                    OMNIVOICE_DATASET_SLUG,
                    OFFLINE_WHEELS_DATASET_SLUG,
                ],
                "competition_sources": [],
                "kernel_sources": [],
                "model_sources": [],
                "docker_image": KAGGLE_PY313_DOCKER,
            }
            (build_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            print(f"Pushing private Kaggle CPU notebook -> {kernel_ref} ...", flush=True)
            push_proc = subprocess.run(
                [kaggle_exe, "kernels", "push", "-p", str(build_dir)],
                env=sub_env,
                capture_output=True,
                text=True,
            )
            print(push_proc.stdout.strip(), flush=True)
            if push_proc.returncode != 0:
                raise RuntimeError(f"kaggle kernels push failed:\n{push_proc.stderr}\n{push_proc.stdout}")
        finally:
            shutil.rmtree(build_dir, ignore_errors=True)

        if not wait:
            time.sleep(6)
            st_proc = subprocess.run([kaggle_exe, "kernels", "status", kernel_ref], env=sub_env, capture_output=True, text=True)
            st_out = (st_proc.stdout + "\n" + st_proc.stderr).strip()
            print(f"Kaggle status: {st_out}", flush=True)
            return st_out

        deadline = time.time() + max(5, timeout_minutes) * 60
        last_status = ""
        while time.time() < deadline:
            time.sleep(20)
            st_proc = subprocess.run([kaggle_exe, "kernels", "status", kernel_ref], env=sub_env, capture_output=True, text=True)
            out_txt = (st_proc.stdout + "\n" + st_proc.stderr).strip()
            if out_txt != last_status:
                print(f"Kaggle status: {out_txt}", flush=True)
                last_status = out_txt
            low = out_txt.lower()
            if "complete" in low:
                if download_dir:
                    download_dir.mkdir(parents=True, exist_ok=True)
                    subprocess.run([kaggle_exe, "kernels", "output", kernel_ref, "-p", str(download_dir)], env=sub_env, check=False)
                return "complete"
            if "error" in low or "cancel" in low:
                if download_dir:
                    download_dir.mkdir(parents=True, exist_ok=True)
                    subprocess.run([kaggle_exe, "kernels", "output", kernel_ref, "-p", str(download_dir)], env=sub_env, check=False)
                raise RuntimeError(f"Kaggle notebook failed: {out_txt}")

        raise TimeoutError(f"Timed out waiting for Kaggle kernel {kernel_ref}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Push & Run USA-Automation OmniVoice CPU pipeline on Kaggle")
    parser.add_argument("--lang", choices=["hi", "en", "both"], default="en")
    parser.add_argument("--count", type=int, default=2)
    parser.add_argument("--privacy", choices=["none", "scheduled", "public", "unlisted", "private"], default="scheduled")
    parser.add_argument("--tts", choices=["omnivoice", "auto", "piper"], default=DEFAULT_TTS_BACKEND if DEFAULT_TTS_BACKEND != "auto" else "omnivoice")
    parser.add_argument("--steps", type=int, default=OMNIVOICE_CPU_NUM_STEP)
    parser.add_argument("--batch", type=int, default=OMNIVOICE_CPU_BATCH)
    parser.add_argument("--niche", type=str, default=None)
    parser.add_argument("--no-wait", action="store_true")
    parser.add_argument("--timeout-min", type=int, default=90)
    parser.add_argument("--out-dir", type=str, default=str(ROOT / "out"))
    args = parser.parse_args()

    langs = ["hi", "en"] if args.lang == "both" else [args.lang]
    push_and_run_kaggle_usa(
        langs=langs,
        tts_backend=args.tts,
        steps=args.steps,
        batch=args.batch,
        count=args.count,
        privacy=args.privacy,
        niche=args.niche,
        wait=not args.no_wait,
        timeout_minutes=args.timeout_min,
        download_dir=Path(args.out_dir) if args.out_dir else None,
    )


if __name__ == "__main__":
    main()
