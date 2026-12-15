"""
USA-Automation Gmail Upload & Error Alert Notifier
=================================================
Sends styled HTML Gmail notifications when USA-Automation uploads/schedules
each YouTube Short (or fails cleanly) using env vars or gmail_config.json.
"""

from __future__ import annotations

from email.message import EmailMessage
import html
import json
import os
import smtplib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import GMAIL_CONFIG_FILE, PARENT_GMAIL_CONFIG_FILE


def load_gmail_config() -> Dict[str, str]:
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    to = os.environ.get("NOTIFY_TO_EMAIL", "").strip()
    if user and pw:
        return {
            "gmail_user": user,
            "gmail_app_password": pw.replace(" ", ""),
            "notify_to_email": to or user,
        }
    for cfg_path in (GMAIL_CONFIG_FILE, PARENT_GMAIL_CONFIG_FILE):
        if cfg_path.exists():
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            u = str(data.get("gmail_user") or "").strip()
            p = str(data.get("gmail_app_password") or "").replace(" ", "").strip()
            r = str(data.get("notify_to_email") or u).strip()
            if u and p:
                return {"gmail_user": u, "gmail_app_password": p, "notify_to_email": r or u}
    return {}


def _send_html_email(
    subject: str,
    badge_text: str,
    badge_bg: str,
    subtitle: str,
    rows: List[Tuple[str, str]],
    cta_text: str,
    cta_url: str,
    plain_text: str,
    to_email: Optional[str] = None,
) -> bool:
    cfg = load_gmail_config()
    sender = cfg.get("gmail_user", "")
    app_pw = cfg.get("gmail_app_password", "")
    recipient = (to_email or cfg.get("notify_to_email") or sender).strip()
    if not sender or not app_pw or not recipient:
        print("⚠️ Gmail alert skipped: GMAIL_USER / GMAIL_APP_PASSWORD not set.", flush=True)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"USA Shorts Automation <{sender}>"
    msg["To"] = recipient
    msg.set_content(plain_text)

    safe_url = html.escape(cta_url)
    rows_html = "\n".join(f"<div><b>{html.escape(k)}:</b> {html.escape(v)}</div>" for k, v in rows)
    msg.add_alternative(
        f"""
        <html>
        <body style="margin:0;padding:24px;background:#020617;font-family:Arial,sans-serif;color:#f8fafc;">
          <div style="max-width:560px;margin:0 auto;background:#0f172a;border:1px solid #06b6d4;border-radius:16px;padding:26px;">
            <span style="display:inline-block;background:{badge_bg};color:#fff;font-weight:800;font-size:12px;padding:5px 14px;border-radius:99px;">
              {html.escape(badge_text)}
            </span>
            <h2 style="margin:14px 0 6px 0;color:#38bdf8;">USA Story Shorts • OmniVoice</h2>
            <p style="margin:0 0 18px 0;color:#94a3b8;font-size:13px;">{html.escape(subtitle)}</p>
            <div style="background:#020617;border:1px solid #1e293b;border-radius:12px;padding:16px;margin-bottom:20px;font-size:14px;line-height:1.7;">
              {rows_html}
            </div>
            <a href="{safe_url}" style="display:block;text-align:center;background:#ef4444;color:#ffffff;font-weight:800;font-size:16px;text-decoration:none;padding:14px 20px;border-radius:10px;">
              {html.escape(cta_text)}
            </a>
          </div>
        </body>
        </html>
        """,
        subtype="html",
    )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as srv:
        srv.login(sender, app_pw)
        srv.send_message(msg)
    print(f"📧 Gmail Upload Alert delivered -> {recipient}", flush=True)
    return True


def send_usa_upload_email(
    watch_url: str,
    title: str,
    visibility_label: str,
    channel_title: str,
    lang: str = "en",
    to_email: Optional[str] = None,
) -> bool:
    return _send_html_email(
        subject=f"🎬 USA SHORT UPLOADED ({visibility_label}): {title[:55]}",
        badge_text=f"🎬 USA SHORT • {visibility_label.upper()}",
        badge_bg="#059669",
        subtitle="Kaggle CPU + OmniVoice TTS Auto-Upload Complete",
        rows=[
            ("Channel", channel_title or "YouTube Channel"),
            ("Language", "USA English" if str(lang).startswith("en") else "Hindi"),
            ("Title", title),
            ("Schedule / Status", visibility_label),
        ],
        cta_text="▶ OPEN YOUTUBE SHORT",
        cta_url=watch_url,
        plain_text=(
            f"USA Short Uploaded!\n\n"
            f"Channel: {channel_title}\n"
            f"Title: {title}\n"
            f"Status: {visibility_label}\n"
            f"Watch: {watch_url}\n"
        ),
        to_email=to_email,
    )


def send_usa_failure_email(reason: str, details: str, to_email: Optional[str] = None) -> bool:
    return _send_html_email(
        subject=f"🚨 [USA Shorts] Pipeline Alert — {reason[:55]}",
        badge_text="🚨 PIPELINE FAILED",
        badge_bg="#dc2626",
        subtitle="USA Story Shorts Automation Error Notification",
        rows=[
            ("Issue", reason),
            ("Details", details[:400]),
        ],
        cta_text="▶ OPEN GITHUB ACTIONS LOGS",
        cta_url="https://github.com/9329238475x-wq/USA-Story-Shorts-Automation/actions",
        plain_text=(
            f"USA Shorts Automation Failed!\n\n"
            f"Issue: {reason}\n"
            f"Details: {details}\n"
            f"Logs: https://github.com/9329238475x-wq/USA-Story-Shorts-Automation/actions\n"
        ),
        to_email=to_email,
    )
