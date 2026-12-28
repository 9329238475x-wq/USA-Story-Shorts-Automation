"""Self-Learning 8-Beat Viral Story Generator (Hindi India Layer + English USA Layer)."""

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

_GEMINI_MIN_INTERVAL_SEC = 10.0
_LAST_CALL_MONO = 0.0

# 36 Diverse Multi-Genre High-Retention Story Niches (far beyond repetitive courtroom/HOA loops!)
STORY_NICHES = [
    # Psychological & Mystery Thrillers
    "Late-Night 911 Call That Matched a Case Closed Ten Years Ago",
    "Hotel Night-Auditor Discovers Room 404 Checked In Under a Dead Guest's Name",
    "Baby Monitor Picks Up a Stranger's Conversation From Inside the Same House",
    "Dashcam Footage From a Bought Used Car Reveals a Vanished Owner's Final Stop",
    "Smart Home Doorbell Sends an Alert at 3:12 AM Showing Someone Exiting From Inside",
    "Psychologist Realizes Her New Patient Is Describing Her Own Husband's Secret Life",
    "Second Phone Found Inside a Thrift-Store Jacket Starts Ringing With Live Warnings",
    "Security Guard Notices the Same Elevator Stopping on a Locked Floor Every Night",
    # Family Secrets & Double Lives
    "DNA Birthday Gift Reveals Half-Sister Was Secretly Raised in the Next Town",
    "Clearing Out Late Grandmother's Attic Reveals Letters Proving a Stolen Identity",
    "Husband Claims Work Trip While His Airline Boarding Pass Drops Out of a Neighbor's Coat",
    "Adopted Daughter Finds Her Birth Certificate Signed by Someone Standing in Her Kitchen",
    "Twin Brother Shows Up at the Hospital Claiming His Identical Brother Died Two Years Ago",
    "Mother's Secret Bank Locker Opens Only to Show Photographs of Her Own Living Child",
    "Wedding Toast Goes Silent When the Bride's Uncle Recognizes the Groom's Real Last Name",
    "Father Left Nothing in the Will Except One Address and a Time-Stamped Receipt",
    # Financial, Scam & Identity Thrillers
    "Bank Teller Spots Her Own Signature Authorizing a Transfer From an Account She Never Opened",
    "Cyber Fraud Victim Traces the Voice Scammer to Someone Sitting at the Same Dinner Table",
    "Accountant Notices One Ghost Employee Paid $90,000 Every Year for Twelve Years",
    "Insurance Investigator Realizes the Burned House Had Only Empty Boxes Inside",
    "Real Estate Buyer Discovers the Seller Already Sold the Exact Same Deed Twice",
    "Pawn Shop Owner Recognizes a Stolen Heirloom Brought In by the Police Detective on the Case",
    # Travel, Flight, Survival & Road-Trip Suspense
    "Overnight Train Passenger Switches Seats — Five Minutes Later Her Original Seat Is Searched",
    "Solo Road-Trip Stop at a Desert Diner Where Everyone Knows Her Real Name",
    "Flight Attendant Finds a Handwritten Warning Slipped Under the First-Class Napkin",
    "Cruise Ship Steward Reports a Cabin Empty While Room Service Keeps Getting Ordered",
    "Rideshare Driver Realizes the Passenger Took a Route Away From Every Airport Exit",
    "Towing Company Opens an Abandoned Storage Van Containing a Sealed Modern Suitcase",
    # Grounded Smart Karma & Power Reversals (kept at ~20% share!)
    "Quiet Intern Discovers Her Boss Secretly Erased Her Name Before a Live Investor Call",
    "Landlord Tries to Illegally Evict a Retired Mechanic — City Zoning File Exposes Everything",
    "Undercover New Owner Fired on Day One by the Regional Manager Stealing Cash",
    "Doctor's Overlooked Blood-Test Timestamp Exposes a Forged Hospital Discharge Note",
    "Small-Town Mayor Denies a Road Permit Until the Old Bridge Deed Surfaces",
    "School Coach Suspended After Questioning Missing Booster-Club Receipts",
    "Hospital Nurse Notices Two Identical Patients Assigned the Exact Same Insurance Policy",
    "Chef Checks the Walk-In Freezer Camera After a Rival Sabotages the Health Inspection",
]

# Clichés strictly banned so Gemini invents fresh, vivid, human details every single time!
BANNED_CLICHES = [
    "locked flash drive", "Exhibit B", "coffee cup stopped halfway",
    "eyebrows shot up", "smirk vanished", "smirk wiped off",
    "second key", "unsealed envelope", "let's be clear", "to be continued",
    "like for part 2", "follow for part 2", "comment for part 2",
    "hi guys", "welcome back", "before we begin",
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
    tags: List[str] = field(default_factory=list)  # ALWAYS [] per user rule!
    total_voice_words: int = 0
    raw_json: Dict[str, Any] = field(default_factory=dict)


_BASE_VIRAL_HASHTAGS_EN = [
    "shorts", "youtubeshorts", "storytime", "redditstories", "plottwist",
    "cliffhanger", "suspense", "thriller", "mystery", "viral", "trending",
    "truestory", "drama", "betrayal", "exposed", "secrets", "shocking",
    "twistending", "storytelling", "satisfying", "oddlysatisfying", "asmr",
    "usashorts", "explore", "fyp", "foryou", "unbelievable", "jawdropping",
    "mindblowing", "crimestory", "realstory", "listenclosely", "waitfortheend",
    "shortstories", "audiostory", "narrative", "bingeworthy", "gripping",
    "emotional", "karma", "justice", "nightshift", "creepy", "scarystory",
]

_BASE_VIRAL_HASHTAGS_HI = [
    "shorts", "youtubeshorts", "hindistories", "storytime", "suspense",
    "plottwist", "cliffhanger", "thriller", "mystery", "viral", "trending",
    "hindistory", "kahani", "raaz", "dramastory", "betrayal", "shocking",
    "twistending", "storytelling", "satisfying", "oddlysatisfying", "asmr",
    "indianshorts", "explore", "fyp", "foryou", "unbelievable", "mindblowing",
    "crimestory", "realstory", "waitfortheend", "shortstories", "audiostory",
    "emotional", "karma", "hindikahaniya", "hindithriller", "suspensestory",
    "hindishorts", "viralkahani", "darkmystery", "midnightstory", "truecrimehindi",
]


def _build_desc_hashtags_only(
    title: str,
    niche: str,
    raw_desc: str,
    raw_hashtags: Any,
    lang: str,
    max_hashtags: int = 52,
) -> str:
    """
    Pack YouTube DESCRIPTION with 45-52 story-specific + viral #hashtags (under YT's 60 cap).
    YouTube snippet.tags box stays strictly EMPTY ([]) per user rule!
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

    for m in re.findall(r"#([A-Za-z0-9_]+)", raw_desc):
        _add_tag(m)
    for m in re.findall(r"[A-Za-z]{4,}", f"{title} {niche}"):
        if m.lower() not in {"this", "that", "with", "from", "until", "before", "during", "when", "what", "were", "have"}:
            _add_tag(m)

    base_pool = _BASE_VIRAL_HASHTAGS_HI if lang == "hi" else _BASE_VIRAL_HASHTAGS_EN
    for base in base_pool:
        _add_tag(base)

    hook_txt = _EMOJI_RE.sub("", re.sub(r"#[A-Za-z0-9_]+", "", raw_desc or "")).strip()
    hook_txt = re.sub(r"\bsrc:[A-Za-z0-9_-]+\b", "", hook_txt, flags=re.IGNORECASE).strip()
    hook_txt = re.sub(r"\s+", " ", hook_txt).strip()
    if not hook_txt:
        hook_txt = (
            "Aakhiri 5 second tak suno — asli twist wahan khulta hai."
            if lang == "hi"
            else "Wait until the final 5 seconds — the real twist hits hard."
        )

    hashtag_block = " ".join(f"#{t}" for t in clean_tags)
    return f"{hook_txt}\n\n{hashtag_block}"[:4900]


def load_story_history() -> Dict[str, Any]:
    if STORY_HISTORY_FILE.exists():
        try:
            data = json.loads(STORY_HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("recent_titles", [])
                data.setdefault("recent_niches", [])
                return data
        except Exception:
            pass
    return {"recent_titles": [], "recent_niches": []}


def save_story_history(history: Dict[str, Any]) -> None:
    STORY_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    history["recent_titles"] = list(history.get("recent_titles", []))[-60:]
    history["recent_niches"] = list(history.get("recent_niches", []))[-30:]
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


def pick_next_niche(history: Optional[Dict[str, Any]] = None, exclude_niches: Optional[set[str]] = None) -> str:
    hist = history or load_story_history()
    recent = set(hist.get("recent_niches", [])[-12:])
    if exclude_niches:
        recent.update(exclude_niches)
    pool = [n for n in STORY_NICHES if n not in recent] or list(STORY_NICHES)
    return random.choice(pool)


def _format_channel_insights_block(insights: Optional[Dict[str, Any]], extra_avoid_titles: Optional[List[str]] = None) -> tuple[str, str]:
    avoid: List[str] = []
    if insights:
        avoid.extend(insights.get("recent_titles", [])[:35])
    if extra_avoid_titles:
        avoid.extend(extra_avoid_titles)
    hist = load_story_history()
    avoid.extend(hist.get("recent_titles", [])[-15:])
    # Dedupe preserving order
    seen: set[str] = set()
    uniq_avoid: List[str] = []
    for t in avoid:
        s = str(t or "").strip()
        low = s.lower()
        if s and low not in seen:
            seen.add(low)
            uniq_avoid.append(s)
    avoid_block = "\n".join(f"- {t}" for t in uniq_avoid[:40]) if uniq_avoid else "- None yet"

    winners = (insights or {}).get("top_winners") or []
    if winners:
        w_lines = [
            f"- \"{w['title']}\" ({w['views']:,} views, {w['likes']:,} likes, {w['comments']:,} comments, eng={w['eng_pct']:.1f}%)"
            for w in winners[:5]
        ]
        winner_block = (
            "DATA-DRIVEN WINNING FORMULA FROM THIS EXACT CHANNEL (LEARN & BEAT IT!):\n"
            + "\n".join(w_lines)
            + "\nAnalyze WHY those top videos got higher views & engagement (curiosity gap, pacing, emotional stakes, ending shock). "
            "Write a BRAND-NEW story with an EVEN STRONGER hook and higher retention — DO NOT reuse any plot or twist from those titles!\n"
        )
    else:
        winner_block = (
            "CHANNEL STATUS: New/growing channel — aim for peak curiosity, relatable high-stakes human drama, "
            "and a jaw-dropping twist that forces comments and rewatches.\n"
        )
    return winner_block, avoid_block


def generate_viral_story(
    lang: str = "en",
    niche: Optional[str] = None,
    api_key: Optional[str] = None,
    model: str = GEMINI_VIDEO_MODEL,
    channel_insights: Optional[Dict[str, Any]] = None,
    extra_avoid_titles: Optional[List[str]] = None,
    exclude_niches: Optional[set[str]] = None,
) -> StoryPlan:
    """
    Generate a masterpiece 2m40s-2m55s (540-620 words) 8-beat open-loop suspense story.
    Uses live channel performance winners (views + engagement) so quality keeps compounding every run!
    """
    norm_lang = "en" if str(lang).lower().startswith("en") else "hi"
    active_key = (api_key or load_gemini_api_key()).strip()
    history = load_story_history()
    chosen_niche = niche or pick_next_niche(history, exclude_niches=exclude_niches)
    winner_block, avoid_block = _format_channel_insights_block(channel_insights, extra_avoid_titles)
    cliche_str = ", ".join(f'"{c}"' for c in BANNED_CLICHES)

    if norm_lang == "hi":
        lang_rules = (
            "LANGUAGE RULES (HINDI INDIA AUDIENCE LAYER):\n"
            "- Write an emotionally gripping story tailored for Indian YouTube Shorts viewers (relatable realistic settings: "
            "Mumbai/Delhi/Jaipur trains, family homes, banks, hospitals, night-shift offices, wedding halls, police stations, small businesses).\n"
            "- Every entry in \"lines\" MUST have TWO keys: \"voice\" and \"caption\".\n"
            "- \"voice\": Natural dramatic spoken Hindi in pure Devanagari script (for Piper hi_IN male voice). "
            "Write numbers as Hindi words (e.g. 'दो लाख', 'तीन बजकर बारह मिनट'). NO emojis, NO hashtags, NO robotic literal translations.\n"
            "- \"caption\": WORD-FOR-WORD Hinglish transliteration of that EXACT Hindi \"voice\" sentence in Roman A-Z letters "
            "(NEVER translate to English! If voice='फ़ोन पर एक अजनबी की आवाज़ आई', caption='Phone par ek ajnabi ki aawaz aayi'). Strictly ZERO Devanagari and ZERO emojis in caption!\n"
            "- \"title\": Curiosity-explosion Hinglish title under 85 chars (NO #Shorts).\n"
            "- \"description\": 1-2 spine-chilling teaser lines in Hinglish WITHOUT spoiling the ending.\n"
            "- \"hashtags\": Array of 45 to 52 story-specific + viral Indian Shorts tags WITHOUT '#'.\n"
        )
    else:
        lang_rules = (
            "LANGUAGE RULES (USA ENGLISH AUDIENCE LAYER):\n"
            "- Write a hyper-realistic American suspense thriller (ordinary US settings: night-shift diner, suburban cul-de-sac, "
            "airport gate, hospital ER, pawn shop, bank counter, rideshare, apartment hallway, county records office).\n"
            "- Every entry in \"lines\" MUST have TWO keys: \"voice\" and \"caption\" (identical clean English text; write big numbers/money naturally in voice like 'forty thousand dollars').\n"
            "- Strictly ZERO emojis and ZERO hashtags inside \"lines\".\n"
            "- \"title\": High-CTR American curiosity title under 90 chars (like viral Reddit/thriller Shorts hooks, NO #Shorts).\n"
            "- \"description\": 1-2 chilling teaser lines WITHOUT spoiling the ending.\n"
            "- \"hashtags\": Array of 45 to 52 story-specific + high-reach US Shorts tags WITHOUT spaces or '#'.\n"
        )

    prompt = (
        "You are a Top-0.1% viral YouTube Shorts master storyteller & thriller writer whose 2:50s audio stories "
        "achieve 85%+ average view duration because viewers literally CANNOT swipe away.\n"
        "Remember: THE STORY ITSELF IS EVERYTHING — visuals are only calming background. Make every single line addictive!\n\n"
        f"SELECTED GENRE / PREMISE: {chosen_niche}\n\n"
        f"{winner_block}\n"
        f"ALREADY-USED TITLES / PLOTS (STRICTLY DO NOT REPEAT OR RESEMBLE):\n{avoid_block}\n\n"
        f"STRICT ANTI-CLICHÉ BAN (NEVER USE ANY OF THESE): {cliche_str}\n\n"
        "STEP 1 — ARCHITECT AN 8-BEAT HIGH-RETENTION SUSPENSE STORYBOARD (JSON \"storyboard\"):\n"
        "- \"beat1_pattern_interrupt_hook\" (0-3s): Drop straight inside the most shocking line/moment. Zero intro, zero warm-up.\n"
        "- \"beat2_fast_setup_stakes\" (3-25s): Concrete time, place, relationships, and immediate danger/betrayal.\n"
        "- \"beat3_first_micro_twist\" (25-50s): A small detail turns completely wrong — forces viewers to lock in.\n"
        "- \"beat4_hidden_clue_contradiction\" (50-80s): Plant one fresh, realistic everyday clue (a voice memo background sound, receipt timestamp, misspelled name, reflection, odometer reading, missed call log) that contradicts someone's story.\n"
        "- \"beat5_midpoint_reversal\" (80-115s): Huge flip! The person the viewer trusted looks suddenly guilty — or the villain was actually hiding something even bigger.\n"
        "- \"beat6_partial_payoff_chocolate\" (115-145s): Give viewers a SMALL delicious taste of truth/payback (like a tiny piece of chocolate!) proving the protagonist caught the lie.\n"
        "- \"beat7_darker_second_secret\" (145-170s): Right when the room thinks it's over, a SECOND far more chilling secret breaks open.\n"
        "- \"beat8_razor_edge_cliffhanger\" (170-177s): SNAP OFF mid-shock on an unforgettable unanswered line or chilling question. "
        "NO wrap-up, NO arrests/morals/lessons, and NEVER say 'to be continued' or 'part 2'.\n\n"
        "STEP 2 — WRITE THE SPOKEN SCRIPT IN \"lines\":\n"
        "- HUMAN-RHYTHM PACING (CRITICAL!): DO NOT make every sentence the same length! Mix short 3-6 word gut-punch lines "
        "('Then my phone lit up.', 'Nobody moved.', 'I checked the date twice.') with crisp 9-15 word vivid narrative lines.\n"
        "- TARGET LENGTH: 42 to 54 varied spoken lines totaling **540 TO 620 WORDS** (MAX 635 words — stays strictly under 3:00 Shorts limit!).\n"
        "- Use concrete sensory details (sounds, exact numbers, dates, body language) — 100% grounded realism, NO sci-fi, NO superheroes.\n\n"
        f"{lang_rules}\n"
        "Return VALID JSON ONLY with EXACT keys:\n"
        "{\n"
        '  "title": "...",\n'
        '  "description": "...",\n'
        '  "hashtags": ["tag1", "tag2", "..."],\n'
        '  "storyboard": {\n'
        '    "beat1_pattern_interrupt_hook": "...",\n'
        '    "beat2_fast_setup_stakes": "...",\n'
        '    "beat3_first_micro_twist": "...",\n'
        '    "beat4_hidden_clue_contradiction": "...",\n'
        '    "beat5_midpoint_reversal": "...",\n'
        '    "beat6_partial_payoff_chocolate": "...",\n'
        '    "beat7_darker_second_secret": "...",\n'
        '    "beat8_razor_edge_cliffhanger": "..."\n'
        '  },\n'
        '  "lines": [{"voice": "...", "caption": "..."}]\n'
        "}"
    )

    def _build_body(mdl_name: str) -> Dict[str, Any]:
        t_cfg: Dict[str, Any] = (
            {"thinkingBudget": 1024, "includeThoughts": False}
            if "2.5" in mdl_name
            else {"thinkingLevel": "low", "includeThoughts": False}
        )
        return {
            "systemInstruction": {
                "parts": [
                    {
                        "text": (
                            "You are a master viral suspense Shorts writer. Design an 8-beat tension & open-loop cliffhanger "
                            "storyboard, then craft a 540-620 word human-rhythm story mixing short 3-6 word punch lines with vivid "
                            "narrative beats. Ban all clichés. End on a chilling unresolved bombshell right before 2:55. Reply JSON only."
                        )
                    }
                ]
            },
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.92,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
                "thinkingConfig": t_cfg,
            },
        }

    models_to_try = [model] + [
        m for m in ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-3-flash-preview", "gemini-2.5-flash-lite") if m != model
    ]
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
                    timeout=45,
                )
                if resp.status_code == 429:
                    last_err_msg = f"{active_model} HTTP 429: {resp.text[:220]}"
                    retry_hdr = str(resp.headers.get("Retry-After") or "").strip()
                    wait_s = float(retry_hdr) if retry_hdr.isdigit() else 12.0
                    print(f"⏳ {active_model} 429 rate-limit; switching/waiting {wait_s:.0f}s...", flush=True)
                    time.sleep(min(wait_s, 25.0))
                    break
                if resp.status_code == 404:
                    last_err_msg = f"{active_model} HTTP 404: {resp.text[:220]}"
                    print(f"⚠️ {active_model} unavailable (404); failing over...", flush=True)
                    break
                if resp.status_code in (500, 502, 503, 504):
                    last_err_msg = f"{active_model} HTTP {resp.status_code}: {resp.text[:220]}"
                    time.sleep(3.0)
                    if attempt == 0:
                        continue
                    break
                if resp.status_code >= 400:
                    raise RuntimeError(f"{active_model} HTTP {resp.status_code}: {resp.text[:350]}")

                payload = resp.json()
                usage = payload.get("usageMetadata") or {}
                if usage.get("totalTokenCount") is not None:
                    print(f"✓ Gemini ({active_model}) [{norm_lang.upper()}] tokens: {usage['totalTokenCount']}", flush=True)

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
                if len(lines) < 12:
                    raise RuntimeError(f"{active_model} returned too few story lines ({len(lines)})")

                title = _EMOJI_RE.sub("", str(parsed.get("title") or "").strip())[:100]
                if not title:
                    title = lines[0].caption[:85]
                desc = _build_desc_hashtags_only(
                    title=title,
                    niche=chosen_niche,
                    raw_desc=str(parsed.get("description") or ""),
                    raw_hashtags=parsed.get("hashtags"),
                    lang=norm_lang,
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
                    tags=[],  # ALWAYS EMPTY per user rule!
                    total_voice_words=word_count,
                    raw_json=parsed,
                )
            except requests.RequestException as exc:
                last_err_msg = f"{active_model} network/timeout: {exc}"
                print(f"⚠️ {active_model} request error ({exc}); trying fallback...", flush=True)
                time.sleep(3.0)
                break

    raise RuntimeError(f"All Gemini models failed for story generation. Last: {last_err_msg}")
