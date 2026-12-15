"""
USA-Automation YouTube Uploader & USA Prime-Time (AM/PM) Auto-Scheduler
=======================================================================
Uploads generated 9:16 OmniVoice Shorts strictly to the USA-Automation channel
(reading YOUTUBE_TOKEN_JSON env or USA-Automation/token.json) and schedules
multiple videos from a single trigger into distinct USA Morning & Evening slots.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone, tzinfo
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import TOKEN_FILE
from email_notifier import send_usa_upload_email

SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]

# Standard USA prime publishing hours in America/New_York (9:00 AM & 7:00 PM ET)
USA_STANDARD_SLOTS: Tuple[Tuple[int, int], ...] = ((9, 0), (19, 0))


class _FallbackUSEasternTZ(tzinfo):
    """Pure-stdlib US Eastern (EST UTC-5 / EDT UTC-4) fallback when OS tzdata is absent."""

    @staticmethod
    def _nth_sunday(year: int, month: int, n: int) -> datetime:
        d = datetime(year, month, 1)
        offset = (6 - d.weekday()) % 7
        return d + timedelta(days=offset + 7 * (n - 1))

    def _is_dst(self, dt: datetime) -> bool:
        y = dt.year
        dst_start = self._nth_sunday(y, 3, 2).replace(hour=2)
        dst_end = self._nth_sunday(y, 11, 1).replace(hour=2)
        naive = dt.replace(tzinfo=None)
        return dst_start <= naive < dst_end

    def utcoffset(self, dt: Optional[datetime]) -> timedelta:
        if dt is None:
            return timedelta(hours=-5)
        return timedelta(hours=-4 if self._is_dst(dt) else -5)

    def dst(self, dt: Optional[datetime]) -> timedelta:
        if dt is None:
            return timedelta(0)
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def tzname(self, dt: Optional[datetime]) -> str:
        return "EDT" if (dt is not None and self._is_dst(dt)) else "EST"


def get_usa_eastern_tz() -> tzinfo:
    try:
        return ZoneInfo("America/New_York")
    except (ZoneInfoNotFoundError, Exception):
        return _FallbackUSEasternTZ()


def load_usa_youtube_credentials(
    token_env_var: str = "YOUTUBE_TOKEN_JSON",
    token_file: Path = TOKEN_FILE,
) -> Credentials:
    """Load credentials ONLY from env or USA-Automation/token.json (never parent Hindi tokens)."""
    env_tok = os.environ.get(token_env_var, "").strip()
    if env_tok:
        creds = Credentials.from_authorized_user_info(json.loads(env_tok), SCOPES)
    elif token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    else:
        raise FileNotFoundError(
            f"Missing USA YouTube credentials ({token_file} or {token_env_var} env). "
            "Run USA-Automation/auth_server.py to log in your USA YouTube channel first."
        )

    if creds.expired and creds.refresh_token:
        creds.refresh(GoogleAuthRequest())
        if token_file.exists() and not env_tok:
            token_file.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("USA YouTube OAuth token expired with no refresh_token. Re-run auth_server.py.")
    return creds


def _fetch_taken_schedule_times(youtube: Any) -> List[datetime]:
    taken: List[datetime] = []
    try:
        ch_resp = youtube.channels().list(part="contentDetails", mine=True).execute().get("items", [])
        if not ch_resp:
            return taken
        uploads_pid = ch_resp[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl_resp = youtube.playlistItems().list(
            part="contentDetails",
            playlistId=uploads_pid,
            maxResults=15,
        ).execute()
        vids = [
            x["contentDetails"]["videoId"]
            for x in pl_resp.get("items", [])
            if (x.get("contentDetails") or {}).get("videoId")
        ]
        if not vids:
            return taken
        v_resp = youtube.videos().list(part="snippet,status", id=",".join(vids)).execute()
        for item in v_resp.get("items", []):
            st = item.get("status", {})
            iso_val = st.get("publishAt")
            if not iso_val and st.get("privacyStatus") == "public":
                iso_val = item.get("snippet", {}).get("publishedAt")
            if not iso_val:
                continue
            try:
                taken.append(datetime.fromisoformat(str(iso_val).replace("Z", "+00:00")).astimezone(timezone.utc))
            except ValueError:
                pass
    except Exception as exc:
        print(f"⚠️ USA schedule lookup note: {exc}", flush=True)
    return taken


def next_usa_publish_slot(
    now_utc: Optional[datetime] = None,
    taken_slots: Optional[List[datetime]] = None,
    slot_slots: Tuple[Tuple[int, int], ...] = USA_STANDARD_SLOTS,
) -> Tuple[str, str, datetime]:
    """
    Pick the next free USA Eastern (America/New_York) Morning (9:00 AM) or Evening (7:00 PM)
    slot within the next ~30 hours, strictly >= 20 minutes ahead and clear of existing slots.
    Returns (utc_iso, human_usa_ist_label, chosen_utc_dt).
    """
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    usa_tz = get_usa_eastern_tz()
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    now_usa = now.astimezone(usa_tz)

    min_allowed = now + timedelta(minutes=20)
    max_window = now + timedelta(hours=32)
    taken = list(taken_slots or [])

    candidates: List[datetime] = []
    for day_offset in range(0, 3):
        day_usa = (now_usa + timedelta(days=day_offset)).replace(second=0, microsecond=0)
        for hr, mn in slot_slots:
            cand_usa = day_usa.replace(hour=hr, minute=mn)
            cand_utc = cand_usa.astimezone(timezone.utc)
            if cand_utc < min_allowed or cand_utc > max_window:
                continue
            if any(abs((cand_utc - t).total_seconds()) < 3600 for t in taken):
                continue
            candidates.append(cand_utc)

    if candidates:
        chosen = min(candidates)
    else:
        chosen = None
        probe = (min_allowed + timedelta(minutes=15)).replace(second=0, microsecond=0)
        for step in range(48):
            cand = probe + timedelta(minutes=30 * step)
            if cand > max_window:
                break
            if not any(abs((cand - t).total_seconds()) < 3600 for t in taken):
                chosen = cand
                break
        if chosen is None:
            chosen = (min_allowed + timedelta(hours=4)).replace(second=0, microsecond=0)

    usa_str = chosen.astimezone(usa_tz).strftime("%d %b %I:%M %p %Z")
    ist_str = chosen.astimezone(ist_tz).strftime("%I:%M %p IST")
    return chosen.strftime("%Y-%m-%dT%H:%M:%SZ"), f"{usa_str} ({ist_str})", chosen


def upload_usa_short(
    video_path: Path,
    title: str = "",
    description: str = "",
    tags: Optional[List[str]] = None,
    privacy_status: str = "scheduled",
    token_env_var: str = "YOUTUBE_TOKEN_JSON",
    token_file: Path = TOKEN_FILE,
    extra_taken_slots: Optional[List[datetime]] = None,
) -> Dict[str, Any]:
    """Upload one rendered USA Short and schedule into the next free USA AM/PM slot."""
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Rendered video not found: {video_path}")

    meta_p = video_path.with_name(video_path.stem + "_metadata.json")
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}

    final_title = (title or str(meta.get("title") or "Unbelievable Real Story #Shorts")).strip()[:100]
    final_desc = (description or str(meta.get("description") or f"{final_title}\n\n#shorts #storytime #redditstories #plottwist #cliffhanger #viral")).strip()[:5000]
    raw_tags = list(tags) if tags else list(meta.get("tags") or [])
    if not raw_tags:
        import re as _re
        raw_tags = _re.findall(r"#([A-Za-z0-9]+)", final_desc)
    clean_tags: List[str] = []
    seen_t: set[str] = set()
    budget = 0
    for t in raw_tags:
        tok = str(t).strip().lstrip("#")
        if not tok or tok.lower() in seen_t:
            continue
        cost = len(tok) + (1 if clean_tags else 0)
        if budget + cost > 470:
            break
        seen_t.add(tok.lower())
        clean_tags.append(tok)
        budget += cost
    lang = "en" if str(meta.get("lang") or "en").startswith("en") else "hi"

    creds = load_usa_youtube_credentials(token_env_var=token_env_var, token_file=token_file)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    status_body: Dict[str, Any] = {
        "privacyStatus": "private" if privacy_status == "scheduled" else privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    publish_label = ""
    chosen_utc: Optional[datetime] = None
    if privacy_status == "scheduled":
        taken = _fetch_taken_schedule_times(youtube)
        if extra_taken_slots:
            taken.extend(extra_taken_slots)
        publish_iso, publish_label, chosen_utc = next_usa_publish_slot(taken_slots=taken)
        status_body["publishAt"] = publish_iso
        print(f"⏰ Scheduling USA Short for: {publish_label} ({publish_iso})", flush=True)

    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True)
    req = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": final_title,
                "description": final_desc,
                "tags": clean_tags,
                "categoryId": "24",
                "defaultLanguage": lang,
                "defaultAudioLanguage": lang,
            },
            "status": status_body,
        },
        media_body=media,
    )

    try:
        response = None
        while response is None:
            status, response = req.next_chunk()
            if status:
                print(f"  Upload progress: {int(status.progress() * 100)}%", flush=True)
    finally:
        try:
            if media.stream():
                media.stream().close()
        except Exception:
            pass

    vid = str(response["id"])
    watch_url = f"https://www.youtube.com/shorts/{vid}"
    print(f"🎉 Uploaded USA Short -> {watch_url} ({publish_label or privacy_status})", flush=True)

    channel_title = "YouTube Channel"
    try:
        ch_resp = youtube.channels().list(part="snippet", mine=True).execute().get("items", [])
        if ch_resp:
            channel_title = str(ch_resp[0]["snippet"].get("title") or channel_title)
        send_usa_upload_email(
            watch_url=watch_url,
            title=final_title,
            visibility_label=publish_label or privacy_status,
            channel_title=channel_title,
            lang=lang,
        )
    except Exception as mail_exc:
        print(f"⚠️ Gmail upload alert skipped: {mail_exc}", flush=True)

    return {
        "video_id": vid,
        "watch_url": watch_url,
        "channel_title": channel_title,
        "privacy": privacy_status,
        "scheduled_label": publish_label,
        "scheduled_utc": chosen_utc,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload & USA-Schedule rendered USA-Automation Short")
    parser.add_argument("--video", type=str, required=True)
    parser.add_argument("--privacy", choices=["scheduled", "public", "unlisted", "private"], default="scheduled")
    args = parser.parse_args()
    upload_usa_short(Path(args.video), privacy_status=args.privacy)


if __name__ == "__main__":
    main()
