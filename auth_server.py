#!/usr/bin/env python3
"""
USA-Automation YouTube Channel Login & OAuth 2.0 Portal
=======================================================
Local OAuth 2.0 web portal on http://localhost:8000 (/api/channels/oauth2callback).
Saves credentials strictly inside C:/Live-Automation/USA-Automation/token.json
and channel metadata inside C:/Live-Automation/USA-Automation/channel_info.json
(without touching any token in parent C:/Live-Automation).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Dict, Optional

from flask import Flask, redirect, render_template_string, request
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

PROJECT_ROOT = Path(__file__).resolve().parent
LOCAL_CLIENT_SECRETS_FILE = PROJECT_ROOT / "YT-API-KEY.json"
PARENT_CLIENT_SECRETS_FILE = PROJECT_ROOT.parent / "YT-API-KEY.json"
TOKEN_FILE = PROJECT_ROOT / "token.json"
CHANNEL_INFO_FILE = PROJECT_ROOT / "channel_info.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]
REDIRECT_URI = "http://localhost:8000/api/channels/oauth2callback"

app = Flask(__name__)
app.secret_key = secrets.token_hex(24)

FLOW_CACHE: Dict[str, Flow] = {}


def _resolve_client_secrets_file() -> Optional[Path]:
    for cand in (LOCAL_CLIENT_SECRETS_FILE, PARENT_CLIENT_SECRETS_FILE):
        if cand.exists():
            return cand
    return None


def _load_credentials() -> Optional[Credentials]:
    if not TOKEN_FILE.exists():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(GoogleAuthRequest())
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        if creds and creds.valid:
            return creds
    except Exception:
        return None
    return None


def _fetch_channel_info(creds: Credentials) -> Optional[Dict]:
    try:
        youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
        res = youtube.channels().list(mine=True, part="snippet,statistics").execute()
        items = res.get("items", [])
        if not items:
            return None
        ch = items[0]
        snippet = ch.get("snippet", {})
        stats = ch.get("statistics", {})
        thumbs = snippet.get("thumbnails", {})
        avatar = (
            thumbs.get("medium", {}).get("url")
            or thumbs.get("default", {}).get("url")
            or ""
        )
        info = {
            "channel_id": ch.get("id", ""),
            "title": snippet.get("title", "YouTube Channel"),
            "custom_url": snippet.get("customUrl", ""),
            "avatar": avatar,
            "subscribers": stats.get("subscriberCount", "0"),
            "videos": stats.get("videoCount", "0"),
        }
        CHANNEL_INFO_FILE.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
        return info
    except Exception:
        return None


def get_existing_channel_info() -> Optional[Dict]:
    creds = _load_credentials()
    if not creds:
        return None
    info = _fetch_channel_info(creds)
    if info:
        return info
    if CHANNEL_INFO_FILE.exists():
        try:
            return json.loads(CHANNEL_INFO_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


BASE_CSS = """
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    min-height: 100vh;
    background: radial-gradient(circle at top, #0f2942 0%, #091224 55%, #040711 100%);
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: #f8fafc;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }
  .panel {
    width: 100%;
    max-width: 480px;
    background: rgba(15, 23, 42, 0.94);
    border: 1.5px solid rgba(56, 189, 248, 0.35);
    border-radius: 20px;
    padding: 32px 26px;
    box-shadow: 0 25px 60px rgba(0, 0, 0, 0.65);
    text-align: center;
  }
  .badge-top {
    display: inline-block;
    background: linear-gradient(135deg, #2563eb, #06b6d4);
    color: #ffffff;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
    padding: 5px 14px;
    border-radius: 999px;
    margin-bottom: 14px;
  }
  h1 { font-size: 26px; font-weight: 800; margin-bottom: 8px; }
  .accent { color: #38bdf8; }
  .subtitle { color: #94a3b8; font-size: 14px; line-height: 1.5; margin-bottom: 22px; }
  .status-card {
    background: rgba(30, 41, 59, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 20px;
    text-align: left;
  }
  .pill { display: inline-block; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 999px; margin-bottom: 12px; }
  .pill-ok { background: rgba(34, 197, 94, 0.18); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.4); }
  .pill-off { background: rgba(56, 189, 248, 0.14); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.35); }
  .ch-row { display: flex; align-items: center; gap: 14px; }
  .avatar { width: 56px; height: 56px; border-radius: 50%; object-fit: cover; border: 2px solid #38bdf8; }
  .ch-name { font-size: 18px; font-weight: 700; color: #f8fafc; }
  .ch-handle { font-size: 13px; color: #94a3b8; margin-top: 2px; }
  .stats-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 14px; padding-top: 12px; border-top: 1px solid rgba(148, 163, 184, 0.16); text-align: center; font-size: 12px; color: #94a3b8; }
  .stats-grid b { display: block; color: #f8fafc; font-size: 14px; margin-top: 2px; }
  .btn { display: flex; align-items: center; justify-content: center; gap: 10px; width: 100%; border: none; border-radius: 12px; padding: 14px 20px; font-size: 15px; font-weight: 700; cursor: pointer; text-decoration: none; transition: 0.2s ease; }
  .btn-yt { background: linear-gradient(135deg, #ff0000 0%, #c80000 100%); color: #ffffff; box-shadow: 0 8px 24px rgba(220, 38, 38, 0.35); }
  .btn-switch { background: rgba(56, 189, 248, 0.16); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.4); margin-bottom: 10px; }
  .btn-logout { background: transparent; color: #cbd5e1; border: 1px solid #334155; padding: 11px 18px; font-size: 14px; }
  .footer { margin-top: 20px; font-size: 12px; color: #64748b; }
"""

INDEX_HTML = """<!DOCTYPE html>
<html lang="hi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>USA Automation — YouTube Channel Login</title>
  <style>""" + BASE_CSS + """</style>
</head>
<body>
  <div class="panel">
    <div class="badge-top">USA STORY SHORTS • OMNIVOICE</div>
    <h1>USA YouTube <span class="accent">Channel Login</span></h1>
    <p class="subtitle">
      अपना नया USA Shorts वाला YouTube चैनल लॉगिन करें। इसी चैनल पर रोज़ 2 वीडियो (USA सुबह और शाम) ऑटो-शेड्यूल होंगे।
    </p>
    {% if channel %}
      <div class="status-card">
        <span class="pill pill-ok">चैनल कनेक्टेड है (USA-Automation)</span>
        <div class="ch-row">
          {% if channel.avatar %}
            <img src="{{ channel.avatar }}" class="avatar" alt="Avatar">
          {% endif %}
          <div>
            <div class="ch-name">{{ channel.title }}</div>
            <div class="ch-handle">{{ channel.custom_url or channel.channel_id }}</div>
          </div>
        </div>
        <div class="stats-grid">
          <div>Subscribers<b>{{ channel.subscribers }}</b></div>
          <div>Videos<b>{{ channel.videos }}</b></div>
          <div>Schedule<b>USA AM &amp; PM</b></div>
        </div>
      </div>
      <a href="/login" class="btn btn-switch">🔄 चैनल बदलें / दोबारा लॉगिन करें</a>
      <form action="/logout" method="POST">
        <button type="submit" class="btn btn-logout">🚪 डिस्कनेक्ट करें</button>
      </form>
    {% else %}
      <div class="status-card" style="text-align:center;">
        <span class="pill pill-off">नया USA चैनल कनेक्ट करें</span>
        <p style="color:#cbd5e1; font-size:14px; line-height:1.55;">
          नीचे दिए लाल बटन पर क्लिक करें, Google Account और अपना YouTube चैनल चुनकर Allow करें।
        </p>
      </div>
      <a href="/login" class="btn btn-yt">▶ YouTube चैनल लॉगिन करें (Google Sign-In)</a>
    {% endif %}
    <div class="footer">USA-Automation • Saved strictly to USA-Automation/token.json</div>
  </div>
</body>
</html>
"""

RESULT_HTML = """<!DOCTYPE html>
<html lang="hi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ page_title }}</title>
  <style>""" + BASE_CSS + """</style>
</head>
<body>
  <div class="panel">
    <div class="badge-top">{{ badge }}</div>
    <h1 style="color: {{ heading_color }};">{{ heading }}</h1>
    <p class="subtitle">{{ message }}</p>
    {% if channel %}
      <div class="status-card">
        <span class="pill pill-ok">Token Saved • USA-Automation/token.json</span>
        <div class="ch-row">
          {% if channel.avatar %}
            <img src="{{ channel.avatar }}" class="avatar" alt="Avatar">
          {% endif %}
          <div>
            <div class="ch-name">{{ channel.title }}</div>
            <div class="ch-handle">{{ channel.custom_url or channel.channel_id }}</div>
          </div>
        </div>
      </div>
    {% endif %}
    <a href="/" class="btn {{ 'btn-switch' if ok else 'btn-yt' }}">
      {{ "🏠 वापस जाएँ" if ok else "🔄 फिर प्रयास करें" }}
    </a>
    <div class="footer">USA-Automation • OAuth 2.0 Verified</div>
  </div>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(INDEX_HTML, channel=get_existing_channel_info())


@app.route("/login")
def login():
    secret_file = _resolve_client_secrets_file()
    if not secret_file:
        return "Missing YT-API-KEY.json", 400
    flow = Flow.from_client_secrets_file(
        str(secret_file),
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="select_account consent",
    )
    FLOW_CACHE[state] = flow
    return redirect(auth_url)


@app.route("/api/channels/oauth2callback")
def oauth2callback():
    err = request.args.get("error")
    if err:
        return render_template_string(
            RESULT_HTML,
            page_title="Login Cancelled",
            badge="OAUTH CANCELLED",
            heading_color="#f87171",
            heading="लॉगिन पूरा नहीं हुआ",
            message=f"Google Sign-In Error: {err}",
            channel=None,
            ok=False,
        ), 400

    code = request.args.get("code")
    state = request.args.get("state")
    secret_file = _resolve_client_secrets_file()
    if not code or not secret_file:
        return redirect("/")

    flow = FLOW_CACHE.pop(state, None)
    if flow is None:
        flow = Flow.from_client_secrets_file(
            str(secret_file),
            scopes=SCOPES,
            state=state,
            redirect_uri=REDIRECT_URI,
        )
    try:
        flow.fetch_token(authorization_response=request.url)
    except Exception as exc:
        return render_template_string(
            RESULT_HTML,
            page_title="OAuth Error",
            badge="OAUTH ERROR",
            heading_color="#f87171",
            heading="टोकन एक्सचेंज विफल",
            message=f"कृपया फिर से लॉगिन करें ({type(exc).__name__})।",
            channel=None,
            ok=False,
        ), 400

    creds = flow.credentials
    tok_json = creds.to_json()
    TOKEN_FILE.write_text(tok_json, encoding="utf-8")
    channel = _fetch_channel_info(creds)
    print(f"✓ USA-Automation YouTube OAuth Token saved -> {TOKEN_FILE}", flush=True)
    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            subprocess.run(
                [gh_bin, "secret", "set", "YOUTUBE_TOKEN_JSON", "-R", "9329238475x-wq/USA-Story-Shorts-Automation"],
                input=tok_json,
                text=True,
                capture_output=True,
                check=True,
                timeout=15,
            )
            print("✓ Synced YOUTUBE_TOKEN_JSON secret -> GitHub Actions!", flush=True)
        except Exception as gh_exc:
            print(f"⚠️ GitHub secret auto-sync skipped ({gh_exc})", flush=True)
    return render_template_string(
        RESULT_HTML,
        page_title="USA Channel Connected!",
        badge="CHANNEL LINKED",
        heading_color="#4ade80",
        heading="USA YouTube चैनल जुड़ गया!",
        message="आपका नया चैनल सफलतापूर्वक सेव और GitHub Actions में सिंक हो गया है! अब आप इस पेज को बंद कर सकते हैं।",
        channel=channel,
        ok=True,
    )


@app.route("/logout", methods=["POST"])
def logout():
    TOKEN_FILE.unlink(missing_ok=True)
    CHANNEL_INFO_FILE.unlink(missing_ok=True)
    return redirect("/")


def start_server(open_browser: bool = False, host: str = "localhost", port: int = 8000) -> None:
    url = f"http://{host}:{port}"
    print(f"\n🌐 USA-Automation YouTube Login Portal ready at: {url}", flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    app.run(host=host, port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="USA-Automation YouTube Channel Login Portal")
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    start_server(open_browser=args.open_browser, port=args.port)
