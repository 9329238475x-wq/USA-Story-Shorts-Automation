"""Gemini 3.8 Flash Viral 3-Minute Story Script Generator (Hindi Test + USA English)."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import random
import re
import time
from typing import Any, Dict, List, Optional

import requests

from config import (
    GEMINI_GENERATE_URL_TPL,
    GEMINI_VIDEO_MODEL,
    STORY_HISTORY_FILE,
    load_gemini_api_key,
)

_GEMINI_MIN_INTERVAL_SEC = 13.0
_LAST_CALL_MONO = 0.0

STORY_NICHES = [
    "Family Inheritance & Secret Will Betrayal Twist",
    "Entitled Relative Demanding Unfair Gift or Money — Instant Karma",
    "Courtroom Custody or Small Claims Judge Expose (Savage Evidence)",
    "Airport Gate / Flight Seat Upgrade Karma Against Arrogant Passenger",
    "Workplace Credit Stealer Exposed in Front of the CEO / Board",
    "Wedding Day Secret Betrayal Revealed at the Exact Right Moment",
    "Greedy Landlord / HOA President Caught Breaking Their Own Rules",
    "School Principal / Strict Teacher Confiscates Item — Backfires Hilariously",
    "Secret Identity / Undercover Owner Humble Comeback",
    "Divorce / Prenup Hidden Assets Twist in Front of Lawyer",
    "Restaurant VIP Rudeness Karma — Waiter / Chef Revenge",
    "Neighbor Stealing Packages / Driveway Space — Clever Trap Payoff",
]

_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002700-\U000027BF"
    "\U00002600-\U000026FF"
    "\u200d\ufe0f"
    "]+",
    flags=re.UNICODE,
)


@dataclass
class StoryLine:
    voice: str
    caption: str


@dataclass
class StoryPlan:
    lang: str
    niche: str
    title: str
    description: str
    storyboard: Dict[str, str] = field(default_factory=dict)
    lines: List[StoryLine] = field(default_factory=list)
    total_voice_words: int = 0
    raw_json: Dict[str, Any] = field(default_factory=dict)


def load_story_history() -> Dict[str, Any]:
    if STORY_HISTORY_FILE.exists():
        data = json.loads(STORY_HISTORY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("recent_titles", [])
            data.setdefault("recent_niches", [])
            return data
    return {"recent_titles": [], "recent_niches": []}


def save_story_history(history: Dict[str, Any]) -> None:
    STORY_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    history["recent_titles"] = list(history.get("recent_titles", []))[-50:]
    history["recent_niches"] = list(history.get("recent_niches", []))[-20:]
    STORY_HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _extract_json_obj(text: str) -> Dict[str, Any]:
    raw = str(text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        raw = fenced.group(1)
    else:
        brace = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if brace:
            raw = brace.group(0)
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini output was not a JSON object")
    return parsed


def _clean_caption_ascii(text: str) -> str:
    cleaned = _EMOJI_RE.sub("", str(text or ""))
    cleaned = re.sub(r"[^\x20-\x7E]", " ", cleaned)
    cleaned = re.sub(r"[^A-Za-z0-9.,!?'\"$%\s-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_voice_text(text: str) -> str:
    cleaned = _EMOJI_RE.sub("", str(text or ""))
    cleaned = re.sub(r"[#*_`~^|<>{}\[\]]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def pick_next_niche(history: Optional[Dict[str, Any]] = None) -> str:
    hist = history or load_story_history()
    recent = set(hist.get("recent_niches", [])[-5:])
    pool = [n for n in STORY_NICHES if n not in recent] or list(STORY_NICHES)
    return random.choice(pool)


def generate_viral_story(
    lang: str = "hi",
    niche: Optional[str] = None,
    api_key: Optional[str] = None,
    model: str = GEMINI_VIDEO_MODEL,
) -> StoryPlan:
    """
    Generate a 2m40s-2m55s (560-650 words) gripping drama story in ONE Gemini request.
    - lang='hi': Devanagari Hindi voice lines (for Piper hi_IN) + crisp Hinglish Roman captions.
    - lang='en': Natural USA English voice + matching English captions.
    """
    norm_lang = "en" if str(lang).lower().startswith("en") else "hi"
    active_key = (api_key or load_gemini_api_key()).strip()
    history = load_story_history()
    chosen_niche = niche or pick_next_niche(history)
    recent_titles = history.get("recent_titles", [])[-12:]
    avoid_block = "\n".join(f"- {t}" for t in recent_titles) if recent_titles else "- None yet"

    if norm_lang == "hi":
        lang_rules = (
            "LANGUAGE RULES (HINDI TEST MODE):\n"
            "- Every entry in \"lines\" MUST have TWO keys: \"voice\" and \"caption\".\n"
            "- \"voice\": Natural conversational spoken Hindi in pure Devanagari script (for Indian Hindi TTS). "
            "Write numbers as words in Hindi (e.g. 'दो लाख' instead of '2,00,000', 'दस मिनट' instead of '10 min'). "
            "No emojis, no hashtags, no English acronyms that TTS misreads.\n"
            "- \"caption\": WORD-FOR-WORD Hinglish transliteration of that EXACT Hindi \"voice\" sentence in Roman A-Z letters "
            "(DO NOT translate to English! If \"voice\" is 'प्रिंसिपल ने मेरा टिफिन छीन लिया', \"caption\" MUST be "
            "'Principal ne mera tiffin chheen liya', NEVER 'Principal grabbed my tiffin'). Strictly ZERO Devanagari and ZERO emojis in caption!\n"
            "- \"title\": Gripping YouTube Shorts title in natural Hinglish under 85 chars (do NOT include #Shorts).\n"
            "- \"description\": Leave empty string \"\" (or 1 crisp Hinglish teaser line max, NO source IDs).\n"
        )
    else:
        lang_rules = (
            "LANGUAGE RULES (USA ENGLISH MODE):\n"
            "- Every entry in \"lines\" MUST have TWO keys: \"voice\" and \"caption\" (use identical clean English text for both, "
            "except write currency/numbers naturally in \"voice\" like 'two hundred dollars' if needed).\n"
            "- Use natural, idiomatic American English storytelling (first-person 'I', realistic US details like gates, HOA, lawyers, Exhibit A, school).\n"
            "- Strictly ZERO emojis and ZERO hashtags inside \"lines\".\n"
            "- \"title\": Compelling curiosity YouTube Shorts title in natural American English under 90 chars (like Reddit/AskReddit viral hooks).\n"
            "- \"description\": Empty string \"\" (top 3M+ Shorts channels leave description clean/empty).\n"
        )

    prompt = (
        f"You are an elite viral YouTube Shorts story scriptwriter whose 2m45s drama stories get 1M+ views.\n"
        f"Topic niche: {chosen_niche}\n\n"
        f"Previously used plots (DO NOT repeat these):\n{avoid_block}\n\n"
        "STEP 1 — DESIGN A TIGHT 6-BEAT STORYBOARD FIRST (put this in \"storyboard\" JSON object):\n"
        "- \"beat1_shock_hook\" (0-4s): Immediate shocking claim/dialogue or betrayal. NEVER say 'Hi guys' or 'Welcome'.\n"
        "- \"beat2_stakes\" (4-30s): Who is involved and why losing hurts deeply.\n"
        "- \"beat3_foreshadow_clue\" (30-55s): Plant ONE concrete detail/object that seems minor now but destroys the villain later (e.g. a receipt, speakerphone, camera, real owner signature).\n"
        "- \"beat4_escalation\" (55-110s): Villain gets greedy/arrogant with vivid dialogue and thinks they won.\n"
        "- \"beat5_twist_proof\" (110-150s): Reveal the planted Beat-3 clue publicly in front of witnesses/judge/family.\n"
        "- \"beat6_karma_payoff\" (150-172s): Savage final comeback & justice + memorable mic-drop last line.\n\n"
        "STEP 2 — WRITE THE FULL SPOKEN SCRIPT IN \"lines\" FOLLOWING ALL 6 BEATS:\n"
        "- Write 38 TO 48 short punchy sentences (10 to 15 words each -> ~520 to 620 total words so audio lands ~2m35s-2m52s).\n\n"
        f"{lang_rules}\n"
        "Return VALID JSON ONLY with EXACT keys:\n"
        "{\n"
        '  "title": "...",\n'
        '  "description": "...",\n'
        '  "storyboard": {\n'
        '    "beat1_shock_hook": "...",\n'
        '    "beat2_stakes": "...",\n'
        '    "beat3_foreshadow_clue": "...",\n'
        '    "beat4_escalation": "...",\n'
        '    "beat5_twist_proof": "...",\n'
        '    "beat6_karma_payoff": "..."\n'
        '  },\n'
        '  "lines": [{"voice": "...", "caption": "..."}]\n'
        "}"
    )

    def _build_body(mdl_name: str) -> Dict[str, Any]:
        t_cfg: Dict[str, Any] = (
            {"thinkingBudget": 512, "includeThoughts": False}
            if "2.5" in mdl_name
            else {"thinkingLevel": "low", "includeThoughts": False}
        )
        return {
            "systemInstruction": {
                "parts": [
                    {
                        "text": (
                            "You first design a 6-beat retention storyboard and then write an addictive 520-620 word "
                            "karma drama Shorts script. Always reply with valid JSON only."
                        )
                    }
                ]
            },
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.85,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
                "thinkingConfig": t_cfg,
            },
        }

    models_to_try = [model] + [m for m in ("gemini-3.7-flash", "gemini-3-flash-preview", "gemini-3.1-flash-lite") if m != model]
    global _LAST_CALL_MONO
    last_err_msg = ""

    for active_model in models_to_try:
        url = GEMINI_GENERATE_URL_TPL.format(model=active_model)
        body = _build_body(active_model)
        for attempt in range(2):
            elapsed = time.monotonic() - _LAST_CALL_MONO
            if _LAST_CALL_MONO > 0 and elapsed < _GEMINI_MIN_INTERVAL_SEC:
                time.sleep(_GEMINI_MIN_INTERVAL_SEC - elapsed)
            try:
                _LAST_CALL_MONO = time.monotonic()
                resp = requests.post(
                    url,
                    headers={"x-goog-api-key": active_key, "Content-Type": "application/json"},
                    json=body,
                    timeout=90,
                )
                if resp.status_code == 429:
                    last_err_msg = f"{active_model} HTTP 429: {resp.text[:220]}"
                    retry_hdr = str(resp.headers.get("Retry-After") or "").strip()
                    wait_s = float(retry_hdr) if retry_hdr.isdigit() else 15.0
                    print(f"⏳ {active_model} 429 rate-limit; switching/waiting {wait_s:.0f}s...", flush=True)
                    time.sleep(min(wait_s, 30.0))
                    break
                if resp.status_code == 404:
                    last_err_msg = f"{active_model} HTTP 404: {resp.text[:220]}"
                    print(f"⚠️ {active_model} unavailable (404); failing over...", flush=True)
                    break
                if resp.status_code in (500, 502, 503, 504):
                    last_err_msg = f"{active_model} HTTP {resp.status_code}: {resp.text[:220]}"
                    print(f"⚠️ {active_model} returned HTTP {resp.status_code}; failing over...", flush=True)
                    time.sleep(3.0)
                    if attempt == 0:
                        continue
                    break
                if resp.status_code >= 400:
                    raise RuntimeError(f"{active_model} HTTP {resp.status_code}: {resp.text[:350]}")

                payload = resp.json()
                usage = payload.get("usageMetadata") or {}
                if usage.get("totalTokenCount") is not None:
                    print(f"✓ Gemini ({active_model}) story tokens: {usage['totalTokenCount']}", flush=True)

                parts = ((payload.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                texts = [
                    str(p.get("text") or "")
                    for p in parts
                    if isinstance(p, dict) and not p.get("thought") and str(p.get("text") or "").strip()
                ]
                parsed = _extract_json_obj("\n".join(texts))
                raw_lines = parsed.get("lines") or []
                lines: List[StoryLine] = []
                for item in raw_lines:
                    if not isinstance(item, dict):
                        continue
                    v_txt = _clean_voice_text(item.get("voice", ""))
                    c_txt = _clean_caption_ascii(item.get("caption") or item.get("voice") or "")
                    if v_txt and c_txt:
                        lines.append(StoryLine(voice=v_txt, caption=c_txt))
                if len(lines) < 10:
                    raise RuntimeError(f"{active_model} returned too few story lines ({len(lines)})")

                title = _EMOJI_RE.sub("", str(parsed.get("title") or "").strip())[:100]
                if not title:
                    title = lines[0].caption[:85]
                desc = _EMOJI_RE.sub("", str(parsed.get("description") or "").strip())[:4500]
                sb = parsed.get("storyboard")
                storyboard = {str(k): str(v) for k, v in sb.items()} if isinstance(sb, dict) else {}
                word_count = sum(len(l.voice.split()) for l in lines)
                return StoryPlan(
                    lang=norm_lang,
                    niche=chosen_niche,
                    title=title,
                    description=desc,
                    storyboard=storyboard,
                    lines=lines,
                    total_voice_words=word_count,
                    raw_json=parsed,
                )
            except requests.RequestException as exc:
                last_err_msg = f"{active_model} network/timeout: {exc}"
                print(f"⚠️ {active_model} request error ({exc}); trying fallback...", flush=True)
                time.sleep(3.0)
                break

    raise RuntimeError(f"All Gemini models failed for story generation. Last: {last_err_msg}")
