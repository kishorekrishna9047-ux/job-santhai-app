"""Python AI Agent orchestrator with interview-style requirement collection,
requirement summary, smart MySQL recommendations, and ordinal job application."""

from __future__ import annotations

import re
import time
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.agent.tools import JobAgentTools
from app.core.logging import get_logger
from app.models.agent_log import AIAgentLog
from app.services.qwen_service import qwen_service
from scripts.train_nlp import (
    CITY_ALIASES,
    JOB_TYPE_ALIASES,
    ROLE_PHRASES,
    SKILL_ALIASES,
    extract_job_type,
)

logger = get_logger(__name__)

ALLOWED_TOOLS = {
    "search_jobs",
    "match_jobs",
    "get_job_details",
    "apply_to_jobs",
    "analyze_resume",
    "get_application_status",
    "update_candidate_profile",
    "none",
}

DISCOVERY_SLOTS = [
    "job_role",
    "location",
    "experience_years",
    "expected_salary",
    "job_type",
    "driving_licence",
    "skills",
]

SKIP_WORDS = {
    "skip",
    "next",
    "no preference",
    "negotiable",
    "any",
    "anything",
    "anything is fine",
    "anywhere",
    "தவிர்க்கவும்",
    "பரவாயில்லை",
    "எதுவும்",
}

GREETING_WORDS = {
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening",
    "vanakkam",
    "வணக்கம்",
    "காலை வணக்கம்",
    "hi bro",
    "hello bro",
}

GENERAL_CONV_PATTERNS = (
    "how are you",
    "epdi irukinga",
    "eppadi irukkinga",
    "nallairukingala",
    "nalla irukkingala",
    "நலமா",
    "எப்படி இருக்கிறீர்கள்",
    "thank you",
    "thanks",
    "nandri",
    "நன்றி",
)

ORDINAL_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"\b(1st|first|one\b.*\bfirst|mudhal)\b|முதல்", re.IGNORECASE), 0),
    (re.compile(r"\b(2nd|second|renduavathu|rendavathu|irandavathu)\b|இரண்டாவது", re.IGNORECASE), 1),
    (re.compile(r"\b(3rd|third|moonavathu|moondravathu)\b|மூன்றாவது", re.IGNORECASE), 2),
    (re.compile(r"\b(4th|fourth|naalavathu)\b|நான்காவது", re.IGNORECASE), 3),
    (re.compile(r"\b(5th|fifth|aindhavathu)\b|ஐந்தாவது", re.IGNORECASE), 4),
]


_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
_NEUTRAL_SHORT_TOKENS = {
    "yes", "y", "no", "n", "ok", "lmv", "hmv", "mcwg", "trichy", "chennai",
    "madurai", "coimbatore", "salem", "karur", "thanjavur", "pudukkottai",
    "full", "part", "time", "full-time", "part-time", "internship", "intern",
    "fresher", "driver", "cook", "electrician", "skip", "negotiable",
    "year", "years", "yr", "yrs", "month", "months", "rupees", "rs", "inr",
}
_TANGLISH_MARKERS = re.compile(
    r"\b(venum|irukku|iruku|enakku|ungalukku|velai|thevai|dhaan|illa|illai|panna|"
    r"pannunga|sollunga|evlo|endha|epdi|eppadi|nalla|vanakkam|nandri|naan|"
    r"mudhal|renduavathu|rendavathu|irandavathu|moonavathu|kadaisi)\b|-la\b|-ku\b",
    re.IGNORECASE,
)


def _detect_message_language(
    message: str,
    nlp_lang: str | None = None,
    active_language: str | None = None,
    preferred_lang: str | None = None,
) -> str:
    """Dynamically detect the language of the user's latest meaningful message."""
    cleaned = message.strip()
    if _TAMIL_CHAR_RE.search(cleaned):
        return "Tamil"

    if _TANGLISH_MARKERS.search(cleaned):
        return "Tanglish"

    words = [w.lower() for w in re.findall(r"[A-Za-z]+", cleaned)]
    meaningful_en = [w for w in words if w not in _NEUTRAL_SHORT_TOKENS and len(w) >= 2]

    # Short/neutral reply (e.g. "20000", "2 years", "Trichy", "LMV", "Yes", "Full-time") -> keep active language
    if not meaningful_en:
        if active_language in {"Tamil", "English", "Tanglish"}:
            return active_language
        if preferred_lang:
            pl = preferred_lang.strip().lower()
            if pl in {"ta", "tamil"}:
                return "Tamil"
            if pl in {"en", "english"}:
                return "English"

    if meaningful_en:
        return "English"
    if nlp_lang:
        rl = nlp_lang.strip().lower()
        if rl in {"ta", "tamil"}:
            return "Tamil"
        if rl == "tanglish":
            return "Tanglish"
    return "English"


def _normalize_language(raw_lang: str | None, preferred_lang: str | None = None) -> str:
    if raw_lang:
        rl = raw_lang.strip().lower()
        if rl in {"ta", "tamil"}:
            return "Tamil"
        if rl == "tanglish":
            return "Tanglish"
        if rl in {"en", "english"}:
            return "English"
    if preferred_lang:
        pl = preferred_lang.strip().lower()
        if pl in {"ta", "tamil"}:
            return "Tamil"
        if pl in {"en", "english"}:
            return "English"
    return "English"


def _detect_explicit_greeting_or_chitchat(lower_msg: str) -> Optional[str]:
    cleaned = re.sub(r"[!.,?]+", "", lower_msg).strip()
    if cleaned in GREETING_WORDS:
        return "GREETING"
    if any(p in lower_msg for p in GENERAL_CONV_PATTERNS):
        return "GENERAL_CONVERSATION"
    return None


def _greeting_reply(language: str) -> str:
    if language == "Tamil":
        return "வணக்கம்! JobSanthai AI Job Assistant-க்கு உங்களை வரவேற்கிறேன். நான் உங்களுக்கு வேலை தேட உதவுகிறேன். உங்களுக்கு என்ன மாதிரியான வேலை வேண்டும்?"
    if language == "Tanglish":
        return "Vanakkam! JobSanthai-ku welcome. Ungalukku enna velai venum?"
    return "Hello! Welcome to JobSanthai. I am your AI Job Assistant. I'll help you find suitable job opportunities. What type of job are you looking for?"


def _general_conv_reply(language: str) -> str:
    if language == "Tamil":
        return "நான் நலமாக இருக்கிறேன்! உங்களுக்குப் பொருத்தமான வேலைவாய்ப்புகளைக் கண்டறிய உதவத் தயாராக இருக்கிறேன்."
    if language == "Tanglish":
        return "Naan nalla irukken! Ungalukku suitable-aana jobs theda help panna ready-ah irukken."
    return "I'm doing great! I'm here to help you find suitable job opportunities."


def _required_interview_slots(collected: dict[str, Any]) -> list[str]:
    """Select context-aware interview questions based on the job role."""
    role = str(collected.get("job_role") or "").lower()
    slots = ["job_role", "location", "experience_years", "expected_salary", "job_type"]
    if "driver" in role:
        slots.append("driving_licence")
    elif any(k in role for k in ("developer", "engineer", "tester", "qa", "analyst", "designer", "accountant", "support")):
        slots.append("skills")
    return slots


def _slot_question(slot: str, language: str, collected: dict[str, Any] | None = None) -> str:
    role = (collected or {}).get("job_role")
    loc = (collected or {}).get("location")
    if language == "Tamil":
        if slot == "experience_years" and role and loc:
            return f"சரி! {loc} பகுதியில் {role} வேலை தேடுகிறீர்கள். உங்களுக்கு எத்தனை வருட அனுபவம் உள்ளது?"
        return {
            "job_role": "சரி! உங்களுக்கு என்ன மாதிரியான வேலை வேண்டும்?",
            "location": "எந்த இடத்தில் வேலை தேடுகிறீர்கள்?",
            "experience_years": "உங்களுக்கு எத்தனை வருட அனுபவம் உள்ளது? (Fresher என்றால் 'Fresher' எனச் சொல்லுங்கள்)",
            "expected_salary": "நன்றி! மாதம் எவ்வளவு சம்பளம் எதிர்பார்க்கிறீர்கள்? (தவிர்க்க 'Negotiable' அல்லது 'skip' எனச் சொல்லலாம்)",
            "job_type": "சரி! உங்களுக்கு Full-time வேலை வேண்டுமா அல்லது Part-time வேலை வேண்டுமா?",
            "driving_licence": "சரி! உங்களிடம் எந்த வகையான Driving Licence (LMV / HMV) உள்ளது?",
            "skills": "உங்களிடம் உள்ள முக்கிய திறன்கள் (Skills) என்ன? (தவிர்க்க 'skip' எனச் சொல்லலாம்)",
        }.get(slot, "உங்கள் வேலைத் தேவையைப் பகிருங்கள்.")
    if language == "Tanglish":
        return {
            "job_role": "Sure! Enna type job thedureenga?",
            "location": "Endha location-la job venum?",
            "experience_years": "Ungalukku evlo experience irukku?",
            "expected_salary": "Expected monthly salary evlo?",
            "job_type": "Full-time, part-time, illa internship ethu venum?",
            "driving_licence": "Ungalukitta enna Driving Licence (LMV / HMV) irukku?",
            "skills": "Ungaloda skills enna?",
        }.get(slot, "Ungal job requirement sollunga.")
    if slot == "experience_years" and role and loc:
        return f"Sure! You're looking for a {role} job in {loc}. How many years of experience do you have?"
    return {
        "job_role": "Sure! What type of job are you looking for?",
        "location": "Great! Which location do you prefer?",
        "experience_years": "How many years of experience do you have? (Say 'Fresher' if none)",
        "expected_salary": "Great! What is your expected monthly salary? (Or say 'Negotiable')",
        "job_type": "Would you prefer full-time, part-time, or internship work?",
        "driving_licence": "What type of driving licence do you have (e.g., LMV, HMV)?",
        "skills": "What key skills do you have? (Say 'skip' if unsure)",
    }.get(slot, "Tell me about the job you are looking for.")


_NEXT_JOB_RE = re.compile(
    r"\b(show\s+more|more\s+jobs|another\s+job|next\s+job|vera\s+job|innum\s+(?:\w+\s+)?job)\b|"
    r"வேறு\s*வேலை|இன்னும்",
    re.IGNORECASE,
)
_DENY_JOB_RE = re.compile(
    r"\b(don'?t\s+want|not\s+interested|no\s+thanks|skip\s+this\s+job|vendam|illa)\b|"
    r"வேண்டாம்|இல்லை",
    re.IGNORECASE,
)


def _classify_semantic_intent(
    lower_msg: str,
    last_asked_slot: Optional[str],
    is_yes: bool,
    is_no: bool,
    ordinal_job_id: Optional[int],
    pending_job_ids: list[int],
    collected: dict[str, Any],
) -> str:
    if lower_msg in {"cancel", "stop", "ரத்து"}:
        return "CANCEL"
    if _detect_explicit_greeting_or_chitchat(lower_msg) == "GREETING":
        return "GREETING"
    if "help" in lower_msg or "உதவி" in lower_msg:
        return "HELP"
    if is_yes and pending_job_ids:
        return "CONFIRM"
    if is_no or _DENY_JOB_RE.search(lower_msg):
        return "DENY"
    if _NEXT_JOB_RE.search(lower_msg):
        return "NEXT_JOB"
    if ordinal_job_id is not None:
        return "SELECT_JOB"
    if "apply" in lower_msg or "விண்ணப்ப" in lower_msg:
        return "APPLY_JOB"
    if any(k in lower_msg for k in ("change", "instead", "prefer", "மாற்று")) and bool(collected):
        return "CHANGE_PREFERENCE"
    if last_asked_slot == "job_role":
        return "PROVIDE_JOB_ROLE"
    if last_asked_slot == "location":
        return "PROVIDE_LOCATION"
    if last_asked_slot == "experience_years":
        return "PROVIDE_EXPERIENCE"
    if last_asked_slot == "expected_salary":
        return "PROVIDE_SALARY"
    if last_asked_slot == "job_type":
        return "PROVIDE_JOB_TYPE"
    return "JOB_SEARCH"


def _build_confirmation_prompt(collected: dict[str, Any], language: str) -> str:
    role = collected.get("job_role") or "Job"
    loc = collected.get("location") or ("Anywhere" if language != "Tamil" else "எந்த இடமும்")
    exp_val = collected.get("experience_years")
    if exp_val == 0:
        exp_str = "Fresher"
    elif exp_val is not None:
        exp_str = f"{exp_val} வருட அனுபவம்" if language == "Tamil" else f"{exp_val} years of experience"
    else:
        exp_str = None
    sal = collected.get("expected_salary")
    sal_str = (
        f"₹{sal:,}"
        if isinstance(sal, int)
        else (str(sal) if sal else None)
    )
    jtype = collected.get("job_type")
    lic = collected.get("driving_licence")
    skills = collected.get("skills")

    if language == "Tamil":
        parts = [f"{loc} பகுதியில் {jtype or ''} {role} வேலை".strip()]
        if exp_str:
            parts.append(exp_str)
        if sal_str:
            parts.append(f"எதிர்பார்க்கும் சம்பளம் {sal_str}")
        if lic and str(lic).lower() != "none":
            parts.append(f"{lic} ஓட்டுநர் உரிமம்")
        elif skills:
            s_str = ", ".join(skills) if isinstance(skills, list) else str(skills)
            parts.append(f"திறன்கள்: {s_str}")
        return f"நீங்கள் {', '.join(parts)} தேடுகிறீர்கள். இது சரியா?"

    parts = [f"a {jtype + ' ' if jtype else ''}{role} job in {loc}"]
    if exp_str:
        parts.append(f"with {exp_str}")
    if sal_str:
        parts.append(f"an expected salary of {sal_str}")
    if lic and str(lic).lower() != "none":
        parts.append(f"and an {lic} driving licence")
    elif skills:
        s_str = ", ".join(skills) if isinstance(skills, list) else str(skills)
        parts.append(f"and skills in {s_str}")
    return f"You're looking for {', '.join(parts)}. Is that correct?"


def _extract_target_city(lower_msg: str) -> Optional[str]:
    """Return the latest-occurring city alias in the message (handles 'from Trichy to Chennai')."""
    best_pos = -1
    best_city: Optional[str] = None
    for alias, canonical in CITY_ALIASES.items():
        idx = lower_msg.rfind(alias)
        if idx > best_pos:
            best_pos = idx
            best_city = canonical
    return best_city


def _build_requirement_summary(collected: dict[str, Any], language: str) -> str:
    role = collected.get("job_role") or "-"
    loc = collected.get("location") or ("Anywhere" if language == "English" else "எந்த இடமும்")
    exp_val = collected.get("experience_years")
    if exp_val == 0:
        exp_str = "Fresher"
    elif exp_val is not None:
        exp_str = f"{exp_val} வருடங்கள்" if language == "Tamil" else f"{exp_val} years"
    else:
        exp_str = "-"
    sal = collected.get("expected_salary")
    sal_str = f"₹{sal:,}" if isinstance(sal, int) else ("Negotiable" if language == "English" else "பேசிக்கொள்ளலாம்")
    jtype = collected.get("job_type") or "-"
    lic = collected.get("driving_licence")
    skills = collected.get("skills")

    if language == "Tamil":
        lines = [
            "உங்களுடைய வேலைத் தேவைகள்:",
            f"- வேலை: {role}",
            f"- இடம்: {loc}",
            f"- அனுபவம்: {exp_str}",
            f"- எதிர்பார்க்கும் சம்பளம்: {sal_str}",
            f"- வேலை வகை: {jtype}",
        ]
        if lic:
            lines.append(f"- Licence: {lic}")
        if skills:
            lines.append(f"- திறன்கள்: {', '.join(skills) if isinstance(skills, list) else skills}")
        lines.append("இந்த விவரங்களின் அடிப்படையில் வேலைகளைத் தேடுகிறேன்.")
        return "\n".join(lines)

    lines = [
        "Your job preferences:",
        f"- Role: {role}",
        f"- Location: {loc}",
        f"- Experience: {exp_str}",
        f"- Expected salary: {sal_str}/month",
        f"- Job type: {jtype}",
    ]
    if lic:
        lines.append(f"- Licence: {lic}")
    if skills:
        lines.append(f"- Skills: {', '.join(skills) if isinstance(skills, list) else skills}")
    lines.append("I'll now search for matching jobs.")
    return "\n".join(lines)


WORD_NUMBERS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30,
    "onnu": 1, "oru": 1, "rendu": 2, "irandu": 2, "moonu": 3, "naalu": 4,
    "anju": 5, "aaru": 6, "ezhu": 7, "ettu": 8, "onbathu": 9, "paththu": 10,
    "padhinanju": 15, "irubadhu": 20, "muppadhu": 30,
    "ஒன்று": 1, "ஒரு": 1, "இரண்டு": 2, "மூன்று": 3, "நான்கு": 4, "ஐந்து": 5,
    "பத்து": 10, "பதினைந்து": 15, "இருபது": 20, "முப்பது": 30,
    "பத்தாயிரம்": 10000, "பதினைந்தாயிரம்": 15000, "இருபதாயிரம்": 20000,
    "இருபத்தைந்தாயிரம்": 25000, "முப்பதாயிரம்": 30000,
}


def _extract_number_from_text(lower: str) -> Optional[float]:
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)", lower)
    if m:
        return float(m.group(1).replace(",", ""))
    for word, val in WORD_NUMBERS.items():
        if word in lower:
            return float(val)
    return None


def _parse_slot_answer(slot: str, text: str) -> Any:
    cleaned = text.strip()
    lower = cleaned.lower()

    if slot == "job_role":
        for phrase, canonical in ROLE_PHRASES:
            if phrase in lower:
                return canonical
        role_clean = re.sub(
            r"\b(job|jobs|role|work|velai|வேலை|வேண்டும்|venum|thevai)\b",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" .,-")
        return role_clean.title() if role_clean else None

    if slot == "location":
        if any(w in lower for w in ("anywhere", "any location", "any city", "எங்கு வேண்டுமானாலும்")):
            return "Anywhere"
        for alias, canonical in CITY_ALIASES.items():
            if alias in lower:
                return canonical
        loc_clean = re.sub(
            r"\b(in|at|city|location|la|-la|prefer|change|instead|to)\b",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip(" .,-")
        return loc_clean.title() if loc_clean else None

    if slot == "skills":
        found = []
        for alias, canonical in SKILL_ALIASES.items():
            if alias in lower and canonical not in found:
                found.append(canonical)
        if found:
            return found
        parts = [p.strip().title() for p in re.split(r"[,;/]+", cleaned) if len(p.strip()) >= 2]
        return parts or None

    if slot == "experience_years":
        if "fresher" in lower or "பிரஷர்" in lower or "no experience" in lower or "none" in lower:
            return 0
        val = _extract_number_from_text(lower)
        if val is not None:
            return int(val) if float(val).is_integer() else val
        return None

    if slot == "driving_licence":
        if lower in {"no", "n", "none", "illai", "illa"} or "இல்லை" in lower:
            return "None"
        for lic in ("hmv", "lmv", "mcwg", "transport", "commercial", "two wheeler", "heavy", "light"):
            if lic in lower:
                return lic.upper()
        return cleaned if len(cleaned) >= 2 else None

    if slot == "job_type":
        extracted = extract_job_type(cleaned)
        if extracted:
            return extracted
        for alias, canonical in JOB_TYPE_ALIASES.items():
            if alias in lower:
                return canonical
        if "either" in lower or "both" in lower or "எதுவாக இருந்தாலும்" in lower:
            return "any"
        return None

    if slot == "expected_salary":
        if "negotiable" in lower or "no preference" in lower or "பேசிக்கொள்ளலாம்" in lower:
            return "Negotiable"
        val = _extract_number_from_text(lower)
        if val is not None:
            ival = int(val)
            if ("k" in lower or "thousand" in lower or "ஆயிரம்" in lower) and ival < 500:
                ival *= 1000
            return ival
        return None

    return None


def _resolve_ordinal_job_id(
    lower_msg: str,
    recommended_ids: list[int],
    recommended_jobs: list[dict[str, Any]] | None = None,
) -> Optional[int]:
    if not recommended_ids:
        return None
    if re.search(r"\b(last|final)\b|கடைசி|kadaisi", lower_msg, re.IGNORECASE):
        return recommended_ids[-1]
    for pat, idx in ORDINAL_PATTERNS:
        if pat.search(lower_msg) and 0 <= idx < len(recommended_ids):
            return recommended_ids[idx]
    for rj in recommended_jobs or []:
        jid = rj.get("id")
        company = str(rj.get("company") or "").strip().lower()
        title = str(rj.get("title") or "").strip().lower()
        if company and len(company) >= 3 and company in lower_msg:
            return int(jid)
        if title and len(title) >= 4 and title in lower_msg:
            return int(jid)
    return None


class JobAgentOrchestrator:
    """Conversational JobSanthai AI Agent with interview discovery, summary, and apply flow."""

    async def handle_message(
        self,
        db: Session,
        message: str,
        user_id: Optional[int],
        bearer_token: Optional[str] = None,
        session_id: Optional[int] = None,
        preferred_language: Optional[str] = None,
        confirm_apply: bool = False,
        pending_job_ids: Optional[list[int]] = None,
        search_context: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        lower_msg = message.lower().strip()
        next_context = dict(search_context or {})
        collected = dict(next_context.get("collected") or {})
        skipped_slots = set(next_context.get("skipped_slots") or [])
        asked_questions = list(next_context.get("asked_questions") or [])
        last_asked_slot = next_context.get("awaiting_slot")
        awaiting_req_confirm = bool(next_context.get("awaiting_requirement_confirmation"))
        active_language = next_context.get("active_language")
        prev_pref_lang = next_context.get("prev_preferred_language")
        lang_manually_selected = bool(next_context.get("language_manually_selected")) or (
            preferred_language is not None
            and prev_pref_lang is not None
            and preferred_language.strip().lower() != str(prev_pref_lang).strip().lower()
        )
        if preferred_language:
            next_context["prev_preferred_language"] = preferred_language
        next_context["language_manually_selected"] = False
        if lang_manually_selected and preferred_language:
            pl = preferred_language.strip().lower()
            if pl in {"ta", "tamil"}:
                active_language = "Tamil"
            elif pl in {"en", "english"}:
                active_language = "English"
        recommended_ids = [int(x) for x in (next_context.get("recommended_job_ids") or [])]
        recommended_jobs = list(next_context.get("recommended_jobs") or [])

        # 1. Deterministic Greeting / Chitchat gate BEFORE any job search
        explicit_chat = _detect_explicit_greeting_or_chitchat(lower_msg)
        if explicit_chat and not confirm_apply and not pending_job_ids:
            from app.services.nlp_service import nlp_service

            nlp_lang = nlp_service.parse_query(message).get("language")
            lang = (
                active_language
                if (lang_manually_selected and active_language in {"Tamil", "English"})
                else _detect_message_language(message, nlp_lang, active_language, preferred_language)
            )
            reply = (
                _greeting_reply(lang)
                if explicit_chat == "GREETING"
                else _general_conv_reply(lang)
            )
            return {
                "reply": reply,
                "intent": explicit_chat,
                "language": lang,
                "tool_used": "none",
                "tool_status": "SUCCESS",
                "tool_result": {"message": reply},
                "jobs": [],
                "requires_confirmation": False,
                "confirmation_action": None,
                "pending_job_ids": [],
                "pending_jobs": [],
                "search_context": {
                    **next_context,
                    "active_language": lang,
                    "prev_preferred_language": preferred_language,
                    "language_manually_selected": False,
                    "intent": explicit_chat,
                    "conversation_stage": "GREETING",
                },
                "llm_used": False,
                "fallback_reason": None,
            }

        # 2. Fast-path deterministic slot answer when in an active interview question,
        # otherwise run NLP + Qwen LLM understanding
        fast_slot_val = (
            _parse_slot_answer(last_asked_slot, message)
            if last_asked_slot and not confirm_apply and not pending_job_ids
            else None
        )
        if fast_slot_val is not None:
            from app.services.nlp_service import nlp_service

            nlp_res = nlp_service.parse_query(message)
            llm_out = {
                "intent": "search_jobs",
                "language": nlp_res.get("language", "English"),
                "entities": {
                    "job_role": nlp_res.get("job_role"),
                    "location": nlp_res.get("location"),
                    "experience_years": nlp_res.get("experience_years"),
                    "skills": nlp_res.get("skills") or [],
                    "salary_expectation": nlp_res.get("salary_expectation"),
                    "job_type": nlp_res.get("job_type"),
                },
                "tool_call": {"name": "search_jobs", "arguments": {}},
                "reply": "",
                "llm_used": False,
                "fallback_reason": None,
            }
        else:
            llm_out = await qwen_service.understand_query(
                text=message,
                preferred_language=active_language if lang_manually_selected else preferred_language,
            )
        intent = llm_out["intent"]
        if lang_manually_selected and active_language in {"Tamil", "English"}:
            language = active_language
        else:
            language = _detect_message_language(
                message, llm_out.get("language"), active_language, preferred_language
            )
        next_context["active_language"] = language
        tool_name = llm_out["tool_call"]["name"]
        tool_args = dict(llm_out["tool_call"].get("arguments") or {})
        entities = dict(llm_out.get("entities") or {})

        if intent in {"greeting", "general_help"} and last_asked_slot is None:
            reply = _greeting_reply(language) if intent == "greeting" else _general_conv_reply(language)
            return {
                "reply": reply,
                "intent": "GREETING" if intent == "greeting" else "GENERAL_CONVERSATION",
                "language": language,
                "tool_used": "none",
                "tool_status": "SUCCESS",
                "tool_result": {"message": reply},
                "jobs": [],
                "requires_confirmation": False,
                "confirmation_action": None,
                "pending_job_ids": [],
                "pending_jobs": [],
                "search_context": next_context or None,
                "llm_used": llm_out["llm_used"],
                "fallback_reason": llm_out.get("fallback_reason"),
            }

        lang_code = "ta" if language == "Tamil" else "en"
        is_yes = (
            lower_msg in {"yes", "y", "ok", "sure", "confirm", "correct", "yes correct", "aam", "sari"}
            or "ஆம்" in lower_msg
            or "சரி" in lower_msg
            or "உறுதி" in lower_msg
        )
        is_no = (
            lower_msg in {"no", "n", "cancel", "illa", "vendam"}
            or bool(_DENY_JOB_RE.search(lower_msg))
        )

        # Resolve ordinal / company / title job reference from displayed recommendations
        ordinal_job_id = _resolve_ordinal_job_id(lower_msg, recommended_ids, recommended_jobs)
        semantic_intent = _classify_semantic_intent(
            lower_msg=lower_msg,
            last_asked_slot=last_asked_slot,
            is_yes=is_yes,
            is_no=is_no,
            ordinal_job_id=ordinal_job_id,
            pending_job_ids=pending_job_ids or [],
            collected=collected,
        )
        next_context["semantic_intent"] = semantic_intent
        summary_prefix = ""
        is_selection_turn = (
            ordinal_job_id is not None
            and bool(recommended_ids)
            and "detail" not in lower_msg
            and "விவரம்" not in lower_msg
        )

        if confirm_apply and pending_job_ids:
            intent = "APPLICATION_SUBMISSION"
            tool_name = "apply_to_jobs"
            tool_args = {
                "job_ids": pending_job_ids,
                "apply_all": False,
                "confirmed": True,
                "language": lang_code,
            }
        elif is_no and pending_job_ids:
            intent = "APPLICATION_RESULT"
            tool_name = "none"
            llm_out["reply"] = (
                "சரி, விண்ணப்பம் ரத்து செய்யப்பட்டது."
                if language == "Tamil"
                else "Okay, application cancelled."
            )
        elif is_no and recommended_ids and not last_asked_slot:
            intent = "DENY"
            tool_name = "none"
            llm_out["reply"] = (
                "சரி, அந்த வேலையைத் தவிர்த்துவிட்டேன். வேறு வேலை பார்க்க வேண்டுமா அல்லது தேவைகளை மாற்ற வேண்டுமா?"
                if language == "Tamil"
                else "Okay, I've skipped that job. Would you like to see another job or update your preferences?"
            )
        elif is_yes and pending_job_ids:
            intent = "APPLICATION_SUBMISSION"
            tool_name = "apply_to_jobs"
            tool_args = {
                "job_ids": pending_job_ids,
                "apply_all": False,
                "confirmed": True,
                "language": lang_code,
            }
        elif awaiting_req_confirm and is_yes:
            intent = "JOB_SEARCH"
            tool_name = "search_jobs"
            summary_prefix = _build_requirement_summary(collected, language)
            next_context["awaiting_requirement_confirmation"] = False
            next_context["requirements_confirmed"] = True
            next_context["conversation_stage"] = "JOB_RECOMMENDATION"
            search_args = {
                "job_role": collected.get("job_role"),
                "location": None
                if str(collected.get("location", "")).lower() == "anywhere"
                else collected.get("location"),
                "skills": collected.get("skills") or [],
                "experience_years": collected.get("experience_years"),
                "salary_expectation": collected.get("expected_salary")
                if isinstance(collected.get("expected_salary"), int)
                else None,
                "job_type": None
                if str(collected.get("job_type", "")).lower() == "any"
                else collected.get("job_type"),
                "driving_licence": collected.get("driving_licence"),
                "offset": 0,
                "limit": 5,
            }
            tool_args = {k: v for k, v in search_args.items() if v is not None}
        elif _NEXT_JOB_RE.search(lower_msg):
            tool_name = "search_jobs"
            intent = "JOB_SEARCH"
            target_city = _extract_target_city(lower_msg)
            prev_offset = int(next_context.get("offset", 0))
            prev_limit = int(next_context.get("limit", 5))
            if target_city and target_city != collected.get("location"):
                collected["location"] = target_city
                new_offset = 0
            else:
                new_offset = prev_offset + prev_limit
            next_context["conversation_stage"] = "JOB_RECOMMENDATION"
            search_args = {
                "job_role": collected.get("job_role"),
                "location": None
                if str(collected.get("location", "")).lower() == "anywhere"
                else collected.get("location"),
                "skills": collected.get("skills") or [],
                "experience_years": collected.get("experience_years"),
                "salary_expectation": collected.get("expected_salary")
                if isinstance(collected.get("expected_salary"), int)
                else None,
                "job_type": None
                if str(collected.get("job_type", "")).lower() == "any"
                else collected.get("job_type"),
                "driving_licence": collected.get("driving_licence"),
                "offset": new_offset,
                "limit": prev_limit,
            }
            tool_args = {k: v for k, v in search_args.items() if v is not None}
        elif "job detail" in lower_msg or "details" in lower_msg or "விவரம்" in lower_msg:
            m = re.search(r"(\d+)", lower_msg)
            tool_name = "get_job_details"
            intent = "JOB_DETAILS"
            if ordinal_job_id is not None:
                tool_args = {"job_id": ordinal_job_id}
            elif m:
                tool_args = {"job_id": int(m.group(1))}
            else:
                tool_args = {"title": entities.get("job_role") or message}
        elif tool_name == "apply_to_jobs" or is_selection_turn or "apply" in lower_msg or "விண்ணப்ப" in lower_msg:
            intent = "APPLICATION_CONFIRMATION"
            tool_name = "apply_to_jobs"
            id_match = re.search(r"\bjob\s*#?\s*(\d+)\b", lower_msg)
            wants_all = "all" in lower_msg or "அனைத்து" in lower_msg
            if ordinal_job_id is not None:
                tool_args["job_ids"] = [ordinal_job_id]
                tool_args["apply_all"] = False
            elif id_match:
                tool_args["job_ids"] = [int(id_match.group(1))]
                tool_args["apply_all"] = False
            elif entities.get("job_role") and not tool_args.get("job_ids"):
                tool_args["job_title"] = entities["job_role"]
                tool_args["apply_all"] = False
            elif pending_job_ids and not tool_args.get("job_ids"):
                tool_args["job_ids"] = pending_job_ids
            elif len(recommended_ids) == 1 and not wants_all:
                tool_args["job_ids"] = [recommended_ids[0]]
                tool_args["apply_all"] = False
            elif len(recommended_ids) > 1 and not wants_all:
                # Ambiguous selection across multiple displayed jobs -> clarify instead of applying to all
                tool_name = "none"
                options_str = ", ".join(
                    f"{i + 1}. {j.get('title')} ({j.get('company')})"
                    for i, j in enumerate(recommended_jobs[:5])
                )
                llm_out["reply"] = (
                    f"பரிந்துரைக்கப்பட்ட வேலைகளில் எதற்கு விண்ணப்பிக்க விரும்புகிறீர்கள்? ({options_str})"
                    if language == "Tamil"
                    else f"Which of the recommended jobs would you like to apply for? Please specify (e.g., 'first job' or 'second job'): {options_str}"
                )
            tool_args["confirmed"] = bool(confirm_apply)
            tool_args["language"] = lang_code
        else:
            is_preference_change = (
                ("instead" in lower_msg or "change" in lower_msg or "prefer" in lower_msg or "மாற்று" in lower_msg)
                and bool(collected.get("job_role"))
            )
            is_discovery_turn = (
                tool_name == "search_jobs"
                or last_asked_slot is not None
                or is_preference_change
                or "need a job" in lower_msg
                or "looking for a job" in lower_msg
                or "job venum" in lower_msg
                or "வேலை" in lower_msg
            )

            if is_preference_change or (
                is_discovery_turn
                and tool_name
                not in {
                    "match_jobs",
                    "get_application_status",
                    "analyze_resume",
                    "update_candidate_profile",
                }
            ):
                intent = "JOB_SEARCH"
                # 1. Merge extracted entities (overwriting changed preferences;
                # never let spurious NER role tokens overwrite an existing role during a non-role slot answer)
                canonical_roles = {canon for _, canon in ROLE_PHRASES}
                for k in ("job_role", "location", "experience_years", "skills", "job_type"):
                    val = entities.get(k)
                    if val in (None, [], ""):
                        continue
                    if (
                        k == "job_role"
                        and collected.get("job_role")
                        and last_asked_slot not in (None, "job_role")
                        and val not in canonical_roles
                    ):
                        continue
                    collected[k] = val
                    skipped_slots.discard(k)
                if entities.get("salary_expectation") not in (None, 0):
                    collected["expected_salary"] = entities["salary_expectation"]
                    skipped_slots.discard("expected_salary")

                if "fresher" in lower_msg or "பிரஷர்" in lower_msg:
                    collected["job_type"] = "fresher"
                    collected["experience_years"] = 0
                else:
                    jt_direct = extract_job_type(message)
                    if jt_direct:
                        collected["job_type"] = jt_direct
                        skipped_slots.discard("job_type")

                target_city = _extract_target_city(lower_msg)
                if target_city:
                    collected["location"] = target_city
                for lic in ("lmv", "hmv", "mcwg"):
                    if re.search(rf"\b{lic}\b", lower_msg):
                        collected["driving_licence"] = lic.upper()
                        break

                # 2. Parse direct answer to the last asked interview question
                parsed_val = None
                if last_asked_slot:
                    if lower_msg in SKIP_WORDS:
                        skipped_slots.add(last_asked_slot)
                    elif collected.get(last_asked_slot) in (None, [], ""):
                        parsed_val = _parse_slot_answer(last_asked_slot, message)
                        if parsed_val not in (None, [], ""):
                            collected[last_asked_slot] = parsed_val
                            skipped_slots.discard(last_asked_slot)

                # 3. Determine next missing interview question (ask one at a time)
                force_search_now = bool(next_context.get("skip_interview")) or any(
                    p in lower_msg
                    for p in ("show jobs", "search now", "find now", "வேலை காட்டு")
                )
                interview_slots = _required_interview_slots(collected)
                next_slot: Optional[str] = None
                if not force_search_now:
                    for s in interview_slots:
                        if collected.get(s) in (None, [], "") and s not in skipped_slots:
                            next_slot = s
                            break

                if next_slot is not None:
                    tool_name = "none"
                    if next_slot not in asked_questions:
                        asked_questions.append(next_slot)
                    answered_fields = [
                        k for k in DISCOVERY_SLOTS if collected.get(k) not in (None, [], "")
                    ]
                    next_context = {
                        "active_language": language,
                        "prev_preferred_language": preferred_language,
                        "language_manually_selected": False,
                        "semantic_intent": semantic_intent,
                        "intent": "JOB_SEARCH",
                        "conversation_stage": "JOB_REQUIREMENT_COLLECTION",
                        "collected": collected,
                        "answered_fields": answered_fields,
                        "pending_question": next_slot,
                        "skipped_slots": sorted(skipped_slots),
                        "asked_questions": asked_questions,
                        "awaiting_slot": next_slot,
                        "awaiting_requirement_confirmation": False,
                        "recommended_job_ids": recommended_ids,
                        "offset": 0,
                        "limit": 5,
                    }
                    # If we already asked this exact slot and still couldn't parse an answer, clarify gently
                    if next_slot == last_asked_slot and parsed_val is None:
                        llm_out["reply"] = (
                            f"மன்னிக்கவும், தெளிவாகப் புரியவில்லை. {_slot_question(next_slot, language, collected)}"
                            if language == "Tamil"
                            else f"Sorry, I didn't catch that clearly. {_slot_question(next_slot, language, collected)}"
                        )
                    else:
                        llm_out["reply"] = _slot_question(next_slot, language, collected)
                elif (
                    asked_questions
                    and not next_context.get("requirements_confirmed")
                    and not awaiting_req_confirm
                    and not force_search_now
                ):
                    tool_name = "none"
                    answered_fields = [
                        k for k in DISCOVERY_SLOTS if collected.get(k) not in (None, [], "")
                    ]
                    next_context = {
                        "active_language": language,
                        "prev_preferred_language": preferred_language,
                        "language_manually_selected": False,
                        "semantic_intent": semantic_intent,
                        "intent": "JOB_SEARCH",
                        "conversation_stage": "REQUIREMENT_CONFIRMATION",
                        "collected": collected,
                        "answered_fields": answered_fields,
                        "pending_question": None,
                        "skipped_slots": sorted(skipped_slots),
                        "asked_questions": asked_questions,
                        "awaiting_slot": None,
                        "awaiting_requirement_confirmation": True,
                        "recommended_job_ids": recommended_ids,
                        "offset": 0,
                        "limit": 5,
                    }
                    llm_out["reply"] = _build_confirmation_prompt(collected, language)
                else:
                    tool_name = "search_jobs"
                    summary_prefix = _build_requirement_summary(collected, language)
                    next_context["intent"] = "JOB_SEARCH"
                    next_context["conversation_stage"] = "JOB_RECOMMENDATION"
                    next_context["awaiting_slot"] = None
                    next_context["awaiting_requirement_confirmation"] = False
                    next_context["requirements_confirmed"] = True
                    next_context["collected"] = collected
                    next_context["skipped_slots"] = sorted(skipped_slots)
                    next_context["asked_questions"] = asked_questions
                    search_args = {
                        "job_role": collected.get("job_role"),
                        "location": None
                        if str(collected.get("location", "")).lower() == "anywhere"
                        else collected.get("location"),
                        "skills": collected.get("skills") or [],
                        "experience_years": collected.get("experience_years"),
                        "salary_expectation": collected.get("expected_salary")
                        if isinstance(collected.get("expected_salary"), int)
                        else None,
                        "job_type": None
                        if str(collected.get("job_type", "")).lower() == "any"
                        else collected.get("job_type"),
                        "offset": 0,
                        "limit": 5,
                    }
                    tool_args = {k: v for k, v in search_args.items() if v is not None}

        if tool_name not in ALLOWED_TOOLS:
            logger.warning("Unknown tool '%s' requested; falling back to 'none'", tool_name)
            tool_name = "none"

        # Execute tool safely
        tools = JobAgentTools(db=db, user_id=user_id, bearer_token=bearer_token)
        t0 = time.perf_counter()
        tool_status = "SUCCESS"
        tool_result: dict[str, Any] = {}

        try:
            if tool_name == "search_jobs":
                tool_result = tools.search_jobs(tool_args)
                recommended_ids = [j["id"] for j in tool_result.get("jobs", [])]
                recommended_jobs = [
                    {
                        "id": j["id"],
                        "title": j.get("title"),
                        "company": j.get("company"),
                        "city": j.get("city"),
                    }
                    for j in tool_result.get("jobs", [])
                ]
                next_context.update(
                    {
                        "collected": collected or tool_result.get("filters", {}),
                        "criteria": tool_result.get("filters", {}),
                        "recommended_job_ids": recommended_ids,
                        "recommended_jobs": recommended_jobs,
                        "offset": tool_result.get("offset", 0),
                        "limit": tool_result.get("limit", 5),
                    }
                )
            elif tool_name == "match_jobs":
                tool_result = tools.match_jobs(tool_args)
                recommended_ids = [j["id"] for j in tool_result.get("jobs", [])]
                recommended_jobs = [
                    {
                        "id": j["id"],
                        "title": j.get("title"),
                        "company": j.get("company"),
                        "city": j.get("city"),
                    }
                    for j in tool_result.get("jobs", [])
                ]
                next_context["recommended_job_ids"] = recommended_ids
                next_context["recommended_jobs"] = recommended_jobs
            elif tool_name == "get_job_details":
                tool_result = tools.get_job_details(tool_args)
            elif tool_name == "apply_to_jobs":
                tool_result = await tools.apply_to_jobs(tool_args)
            elif tool_name == "analyze_resume":
                tool_result = tools.analyze_resume(tool_args)
            elif tool_name == "get_application_status":
                tool_result = tools.get_application_status(tool_args)
            elif tool_name == "update_candidate_profile":
                tool_result = tools.update_candidate_profile(tool_args)
            else:
                tool_result = {"message": llm_out["reply"]}
        except Exception as exc:
            tool_status = "ERROR"
            logger.exception("Agent tool '%s' failed: %s", tool_name, exc)
            tool_result = {"error": str(exc)}

        latency_ms = int((time.perf_counter() - t0) * 1000)

        if user_id and tool_name != "none":
            try:
                db.add(
                    AIAgentLog(
                        session_id=session_id,
                        user_id=user_id,
                        tool_name=tool_name,
                        tool_input=tool_args,
                        tool_output=tool_result,
                        status=tool_status,
                        latency_ms=latency_ms,
                    )
                )
                db.commit()
            except Exception as log_exc:
                db.rollback()
                logger.warning("Failed to write ai_agent_logs: %s", type(log_exc).__name__)

        jobs = tool_result.get("jobs", [])
        requires_conf = bool(tool_result.get("requires_confirmation", False))
        pending_ids = tool_result.get("pending_job_ids", [])
        pending_jobs = tool_result.get("pending_jobs", [])

        reply = self._compose_reply(
            base_reply=llm_out["reply"],
            tool_name=tool_name,
            tool_result=tool_result,
            language=language,
            requires_conf=requires_conf,
            summary_prefix=summary_prefix,
        )

        return {
            "reply": reply,
            "intent": intent,
            "language": language,
            "tool_used": tool_name,
            "tool_status": tool_status,
            "tool_result": tool_result,
            "jobs": jobs,
            "requires_confirmation": requires_conf,
            "confirmation_action": "apply_to_jobs" if requires_conf else None,
            "pending_job_ids": pending_ids,
            "pending_jobs": pending_jobs,
            "search_context": next_context or None,
            "llm_used": llm_out["llm_used"],
            "fallback_reason": llm_out.get("fallback_reason"),
        }

    @staticmethod
    def _compose_reply(
        base_reply: str,
        tool_name: str,
        tool_result: dict[str, Any],
        language: str,
        requires_conf: bool,
        summary_prefix: str = "",
    ) -> str:
        if requires_conf:
            pjobs = tool_result.get("pending_jobs", [])
            if len(pjobs) == 1:
                j = pjobs[0]
                if language == "Tamil":
                    return f"{j['title']} - {j['company']} ({j['city']}) வேலைக்கு விண்ணப்பிக்க விரும்புகிறீர்களா? உறுதிப்படுத்தவும்."
                if language == "Tanglish":
                    return f"{j['title']} - {j['company']} ({j['city']}): Indha job-ku apply pannalama? Confirm panna 'Yes' sollunga."
                return f"Sure! You're applying for the {j['title']} position at {j['company']} ({j['city']}). Shall I proceed?"
            summary = "; ".join(
                f"{j['title']} - {j['company']} ({j['city']})" for j in pjobs
            )
            if language == "Tamil":
                return f"{summary}: இந்த வேலைக்கு விண்ணப்பிக்க விரும்புகிறீர்களா? உறுதிப்படுத்தவும்."
            if language == "Tanglish":
                return f"{summary}: Indha job-ku apply pannalama? Confirm panna 'Yes' sollunga."
            return f"Are you sure you want to submit your application for {summary}?"

        if tool_name in ("search_jobs", "match_jobs"):
            count = tool_result.get("count", 0)
            req_loc = tool_result.get("requested_location")
            exact_loc_count = tool_result.get("exact_location_count", count)
            req_sal = tool_result.get("requested_salary")
            exact_sal_count = tool_result.get("exact_salary_count", count)
            notes: list[str] = []

            if count == 0:
                body = (
                    "தற்போது உங்கள் தேவைகளுக்குப் பொருத்தமான வேலைகள் எதுவும் கிடைக்கவில்லை. வேறு வேலை வகை அல்லது இடத்தில் தேட விரும்புகிறீர்களா?"
                    if language == "Tamil"
                    else "No matching jobs are currently available for those exact requirements. Would you like to try another role or location?"
                )
            else:
                if req_loc and exact_loc_count == 0:
                    notes.append(
                        f"குறிப்பு: {req_loc} பகுதியில் நேரடி வேலைகள் இல்லை; அருகிலுள்ள/பிற நகர வேலைகள் கீழே காட்டப்பட்டுள்ளன."
                        if language == "Tamil"
                        else f"Note: No exact matches were found in {req_loc}. Showing available options in other cities below."
                    )
                if req_sal and exact_sal_count == 0:
                    notes.append(
                        f"குறிப்பு: ₹{req_sal:,}/மாதம் சம்பளத்திற்கு நேரடி வேலைகள் இல்லாததால், குறைந்த சம்பள வாய்ப்புகள் தனியாகக் காட்டப்பட்டுள்ளன."
                        if language == "Tamil"
                        else f"Note: No jobs met your ₹{req_sal:,}/month expectation; lower-paying options are shown below."
                    )
                if language == "Tamil":
                    body = "உங்களுக்காக பொருத்தமான வேலைகளைக் கண்டுபிடித்துள்ளேன். இதில் எந்த வேலைக்கு விண்ணப்பிக்க விரும்புகிறீர்கள்?"
                elif language == "Tanglish":
                    body = f"Ungalukku {count} suitable jobs kidaichirukku. Ethukku apply pannanum?"
                else:
                    body = f"I've found {count} matching job option(s) for you. Which job would you like to apply for?"
                if notes:
                    body = "\n".join(notes) + "\n\n" + body
            return f"{summary_prefix}\n\n{body}" if summary_prefix else body

        if tool_name == "get_job_details":
            job = tool_result.get("job")
            if not job:
                if language == "Tamil":
                    return "தேர்ந்தெடுக்கப்பட்ட வேலை விவரம் கிடைக்கவில்லை."
                return tool_result.get("message") or "Job not found."
            if language == "Tamil":
                return (
                    f"{job['title']} - {job['company']} ({job['city']}) • "
                    f"சம்பளம்: ₹{job['salary_min']}-₹{job['salary_max']}/மாதம் • "
                    f"அனுபவம்: {job['min_experience']} • திறன்கள்: {job['required_skills']}."
                )
            return (
                f"{job['title']} at {job['company']} ({job['city']}) • "
                f"₹{job['salary_min']}-₹{job['salary_max']}/mo • "
                f"Exp: {job['min_experience']} • Skills: {job['required_skills']}. "
                f"{job['description']}"
            )

        if tool_name == "apply_to_jobs":
            applied = tool_result.get("applied_count", 0)
            skipped = tool_result.get("skipped_count", 0)
            if applied > 0:
                return (
                    "உங்கள் விண்ணப்பம் வெற்றிகரமாக சமர்ப்பிக்கப்பட்டது!"
                    if language == "Tamil"
                    else "Your job application has been submitted successfully!"
                )
            if skipped > 0:
                return (
                    "இந்த வேலைக்கு நீங்கள் ஏற்கனவே விண்ணப்பித்துள்ளீர்கள்."
                    if language == "Tamil"
                    else "You have already applied for this job."
                )
            return tool_result.get("message") or base_reply

        if tool_name == "get_application_status":
            count = tool_result.get("count", 0)
            if language == "Tamil":
                return f"நீங்கள் இதுவரை {count} வேலைகளுக்கு விண்ணப்பித்துள்ளீர்கள்."
            return f"You have {count} submitted job application(s)."

        if tool_name == "update_candidate_profile" and tool_result.get("updated"):
            if language == "Tamil":
                return "உங்கள் சுயவிவரம் வெற்றிகரமாக புதுப்பிக்கப்பட்டது."
            return "Your candidate profile has been updated."

        return base_reply


agent_orchestrator = JobAgentOrchestrator()
