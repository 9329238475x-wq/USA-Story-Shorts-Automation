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
    "Family Inheritance & Secret Safe Will Twist (Shocking Last Page Reveal)",
    "Entitled Relative Demands Home or Money — Hidden Trap Backfires Mid-Confrontation",
    "Courtroom Small Claims / Custody Judge Expose (Exhibit B Bombshell)",
    "Airport Gate / First-Class Upgrade Entitlement — Blacklisted Passenger Twist",
    "Workplace Credit Stealer Exposed During Live Boardroom Audit",
    "Wedding Altar Microphone / Hidden Folder Secret Revealed Before I Do",
    "Corrupt HOA President / Greedy Landlord Caught With Unsealed City Records",
    "Strict School Principal Confiscates Heirloom — Real Police Audit Twist",
    "Undercover Real Owner Humiliated by Arrogant Manager During Inspection",
    "Divorce Lawyer Discovery — Hidden Offshore Account & Unknown Co-Signer",
    "VIP Diner Rude Customer Karma — Kitchen Camera & Unpaid Debt Twist",
    "Neighbor Stealing Packages & Driveway — Court Subpoena & Hidden Camera",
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
    tags: List[str] = field(default_factory=list)
    total_voice_words: int = 0
    raw_json: Dict[str, Any] = field(default_factory=dict)


_BASE_VIRAL_HASHTAGS = [
    "shorts", "youtubeshorts", "storytime", "redditstories", "plottwist",
    "cliffhanger", "suspense", "karma", "instantkarma", "viral", "trending",
    "truestory", "drama", "betrayal", "exposed", "justice", "shocking",
    "thriller", "mystery", "courtroom", "familydrama", "twistending",
    "storytelling", "satisfying", "oddlysatisfying", "asmr", "relaxing",
    "usashorts", "explore", "fyp", "foryou", "revenge", "secrets",
    "unbelievable", "jawdropping", "mindblowing", "crimestory", "realstory",
    "listenclosely", "waitfortheend", "shortstories", "audiostory",
    "narrative", "bingeworthy", "gripping", "emotional", "crazy", "insane",
]


def _build_seo_hashtags_and_tags(
    title: str,
    niche: str,
    raw_desc: str,
    raw_hashtags: Any,
    max_hashtags: int = 55,
) -> tuple[str, List[str]]:
    """
    Pack YouTube description with 45-55 story-relevant + viral #hashtags (safely under
    YouTube's 60-hashtag ignore threshold) and pack snippet.tags inside YouTube's 500-char limit.
    """
    seen_lower: set[str] = set()
    clean_tags: List[str] = []

    def _add_tag(candidate: str) -> None:
        if len(clean_tags) >= max_hashtags:
            return
        tok = re.sub(r"[^A-Za-z0-9]", "", str(candidate or "").lstrip("#"))
        if len(tok) < 3 or tok.lower().startswith("src"):
            return
        low = tok.lower()
        if low in seen_lower:
            return
        seen_lower.add(low)
        clean_tags.append(tok)

    if isinstance(raw_hashtags, list):
        for item in raw_hashtags:
            _add_tag(str(item))
    elif isinstance(raw_hashtags, str):
        for item in re.split(r"[\s,]+", raw_hashtags):
            _add_tag(item)

    # Extract any #tags Gemini may have placed inside description + key story words from title/niche
    for m in re.findall(r"#([A-Za-z0-9_]+)", raw_desc):
        _add_tag(m)
    for m in re.findall(r"[A-Za-z]{4,}", f"{title} {niche}"):
        if m.lower() not in {"this", "that", "with", "from", "until", "before", "during", "when", "what"}:
            _add_tag(m)

    for base in _BASE_VIRAL_HASHTAGS:
        _add_tag(base)

    # Clean hook sentence (strip inline #tags and any accidental src: IDs)
    hook_txt = _EMOJI_RE.sub("", re.sub(r"#[A-Za-z0-9_]+", "", raw_desc or "")).strip()
    hook_txt = re.sub(r"\bsrc:[A-Za-z0-9_-]+\b", "", hook_txt, flags=re.IGNORECASE).strip()
    hook_txt = re.sub(r"\s+", " ", hook_txt).strip()
    if not hook_txt:
        hook_txt = "Wait until the final second — the twist changes everything."

    hashtag_block = " ".join(f"#{t}" for t in clean_tags)
    final_desc = f"{hook_txt}\n\n{hashtag_block}"[:4900]

    # Pack YouTube snippet.tags safely under 480 chars (YouTube API rejects >500 chars total)
    yt_tags: List[str] = []
    char_budget = 0
    for t in clean_tags:
        cost = len(t) + (1 if yt_tags else 0)
        if char_budget + cost > 470:
            break
        yt_tags.append(t)
        char_budget += cost

    return final_desc, yt_tags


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
            "- \"description\": 1-2 short suspense teaser lines in natural Hinglish (NEVER include source video IDs).\n"
            "- \"hashtags\": Array of 45 TO 55 story-specific + viral Shorts hashtags WITHOUT '#' (e.g. ['storytime', 'plottwist', 'cliffhanger', ...]) covering characters, court/family drama, suspense, karma, and viral Shorts discovery.\n"
        )
    else:
        lang_rules = (
            "LANGUAGE RULES (USA ENGLISH MODE):\n"
            "- Every entry in \"lines\" MUST have TWO keys: \"voice\" and \"caption\" (use identical clean English text for both, "
            "except write currency/numbers naturally in \"voice\" like 'two hundred dollars' if needed).\n"
            "- Use natural, idiomatic American English storytelling (first-person 'I', realistic US details like gates, HOA, lawyers, Exhibit A, school).\n"
            "- Strictly ZERO emojis and ZERO hashtags inside \"lines\".\n"
            "- \"title\": Compelling curiosity YouTube Shorts title in natural American English under 90 chars (like Reddit/AskReddit viral hooks).\n"
            "- \"description\": 1-2 short intriguing teaser lines WITHOUT spoiling the ending (e.g. 'They thought I signed away my house... until the last 5 seconds.'). NEVER include source video IDs.\n"
            "- \"hashtags\": Array of 45 TO 55 hyper-relevant story-specific + high-reach US Shorts hashtags WITHOUT spaces (e.g. ['storytime', 'redditstories', 'plottwist', 'cliffhanger', 'inheritance', 'courtroomdrama', ...]).\n"
        )

    prompt = (
        f"You are an elite viral YouTube Shorts thriller & drama scriptwriter whose 2m55s open-loop stories get 2M+ views and massive comment engagement.\n"
        f"Topic niche: {chosen_niche}\n\n"
        f"Previously used plots (DO NOT repeat these):\n{avoid_block}\n\n"
        "CORE PSYCHOLOGICAL RULE — NEVER FINISH THE STORY CLEANLY!\n"
        "Give the viewer ONLY a small delicious taste of the truth/payback (like letting them taste a tiny piece of chocolate), "
        "and CUT OFF at 2:55 right when the BIGGEST twist starts unfolding so viewers are left stunned in suspense.\n\n"
        "STEP 1 — DESIGN A HIGH-TENSION 6-BEAT SUSPENSE STORYBOARD (put this in \"storyboard\" JSON object):\n"
        "- \"beat1_shock_hook\" (0-4s): Cold open straight inside a shocking betrayal, threat, or courtroom/family bombshell. NEVER say 'Hi guys', 'Welcome', or backstory warm-up.\n"
        "- \"beat2_stakes\" (4-35s): Sharp dialogue, specific numbers/dates/places, cruel antagonist laughing in the protagonist's face, clear high stakes.\n"
        "- \"beat3_foreshadow_clue\" (35-70s): Quietly plant ONE hyper-specific physical clue (a locked flash drive, second key, timestamp, hidden speakerphone, unsealed envelope) AND create an unanswered question.\n"
        "- \"beat4_escalation\" (70-125s): Antagonist doubles down publicly in front of witnesses (judge, CEO, family, cops). Every 20s drop a micro-surprise so nobody swipes away. Protagonist appears cornered.\n"
        "- \"beat5_first_chocolate_taste\" (125-155s): PARTIAL PAYOFF ONLY — the Beat-3 clue triggers just enough to wipe the smirk off the villain's face and prove the protagonist wasn't lying (one devastating truth lands, giving viewers that first sweet rush of vindication).\n"
        "- \"beat6_cliffhanger_cutoff\" (155-177s): UNRESOLVED CLIFFHANGER ENDING — DO NOT wrap up the aftermath, DO NOT summarize arrests/penalties, DO NOT preach a moral lesson, and NEVER say 'to be continued' or 'like for part 2'. "
        "Instead, right while the room is celebrating or reeling from Beat 5, trigger a SECOND, MUCH DARKER BOMBSHELL that flips everything upside down (e.g. page two turns over showing an impossible signature, a voice on the recording belongs to someone in the room, or police knock asking for the protagonist too) — "
        "END ON THE EXACT FINAL RAZOR-EDGE REVEAL LINE OR CHILLING QUESTION so viewers immediately think 'WAIT WHAT HAPPENED NEXT?!' and rewatch/comment.\n\n"
        "STEP 2 — WRITE THE FULL SPOKEN SCRIPT IN \"lines\" FOLLOWING ALL 6 BEATS:\n"
        "- STRICT LENGTH LIMIT: Write 40 TO 45 short spoken sentences, strictly 12 to 14 words per sentence -> TOTAL MUST BE 550 TO 630 WORDS MAX (NEVER exceed 640 words or it breaks the 3-minute YouTube Shorts ceiling!).\n"
        "- GROUNDED REALISM ONLY: Keep it 100% realistic modern American drama (courts, wills, notarized deeds, bank transfers, dashcams, HOA/HR logs). NO sci-fi, NO spies, NO fake gunfights or cartoon action.\n"
        "- Use vivid emotional reactions ('Her coffee cup stopped halfway to her lips', 'The judge's eyebrows shot up') and tight suspense pacing.\n\n"
        f"{lang_rules}\n"
        "Return VALID JSON ONLY with EXACT keys:\n"
        "{\n"
        '  "title": "...",\n'
        '  "description": "...",\n'
        '  "hashtags": ["tag1", "tag2", "... (45 to 55 story-specific & viral tags)"],\n'
        '  "storyboard": {\n'
        '    "beat1_shock_hook": "...",\n'
        '    "beat2_stakes": "...",\n'
        '    "beat3_foreshadow_clue": "...",\n'
        '    "beat4_escalation": "...",\n'
        '    "beat5_first_chocolate_taste": "...",\n'
        '    "beat6_cliffhanger_cutoff": "..."\n'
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
                            "You are a master viral suspense Shorts writer. First build a 6-beat tension & open-loop cliffhanger "
                            "storyboard, then write a grounded realistic 550-630 word story (12-14 words per sentence, max 640 words) "
                            "that gives only a small taste of justice before snapping off on a chilling unresolved bombshell right at 2:50. "
                            "Never wrap up the aftermath, never add sci-fi/guns, and never say 'to be continued'. Reply with valid JSON only."
                        )
                    }
                ]
            },
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.90,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
                "thinkingConfig": t_cfg,
            },
        }

    models_to_try = [model] + [m for m in ("gemini-3-flash-preview", "gemini-3.7-flash", "gemini-3.1-flash-lite") if m != model]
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
                    timeout=35,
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
                desc, yt_tags = _build_seo_hashtags_and_tags(
                    title=title,
                    niche=chosen_niche,
                    raw_desc=str(parsed.get("description") or ""),
                    raw_hashtags=parsed.get("hashtags"),
                )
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
                    tags=yt_tags,
                    total_voice_words=word_count,
                    raw_json=parsed,
                )
            except requests.RequestException as exc:
                last_err_msg = f"{active_model} network/timeout: {exc}"
                print(f"⚠️ {active_model} request error ({exc}); trying fallback...", flush=True)
                time.sleep(3.0)
                break

    raise RuntimeError(f"All Gemini models failed for story generation. Last: {last_err_msg}")
