"""Python AI Agent orchestrator with conversational job-discovery slot filling."""

from __future__ import annotations

import re
import time
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.agent.tools import JobAgentTools
from app.core.logging import get_logger
from app.models.agent_log import AIAgentLog
from app.services.qwen_service import qwen_service
from scripts.train_nlp import CITY_ALIASES, JOB_TYPE_ALIASES, ROLE_PHRASES, SKILL_ALIASES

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
    "skills",
    "experience_years",
    "job_type",
    "salary_expectation",
]

SKIP_WORDS = {"skip", "next", "no preference", "any", "anything", "anything is fine", "தவிர்க்கவும்", "பரவாயில்லை", "எதுவும்"}


def _slot_question(slot: str, language: str) -> str:
    if language == "Tamil":
        return {
            "job_role": "நிச்சயமாக! நீங்கள் எந்த வகையான வேலை தேடுகிறீர்கள்?",
            "location": "எந்த நகரம் அல்லது பகுதியில் வேலை செய்ய விரும்புகிறீர்கள்?",
            "skills": "உங்களிடம் உள்ள முக்கிய திறன்கள் (Skills) என்ன? (தவிர்க்க 'skip' எனச் சொல்லலாம்)",
            "experience_years": "நீங்கள் பிரஷரா (Fresher) அல்லது முன் அனுபவம் உள்ளவரா? எத்தனை ஆண்டுகள்?",
            "job_type": "நீங்கள் Full-time, Part-time அல்லது Internship எதை விரும்புகிறீர்கள்?",
            "salary_expectation": "மாதத்திற்கு எவ்வளவு சம்பளம் எதிர்பார்க்கிறீர்கள்? (தவிர்க்க 'skip' எனச் சொல்லலாம்)",
        }.get(slot, "உங்கள் வேலைத் தேவையைப் பகிருங்கள்.")
    if language == "Tanglish":
        return {
            "job_role": "Sure! Enna job role theduringa?",
            "location": "Endha city illa area prefer panringa?",
            "skills": "Ungaloda skills enna? (Skip panna 'skip' sollunga)",
            "experience_years": "Neenga fresher-ah illa experience irukka? Evlo years?",
            "job_type": "Full-time, part-time, illa internship ethu venum?",
            "salary_expectation": "Expected monthly salary evlo? (Skip panna 'skip' sollunga)",
        }.get(slot, "Ungal job requirement sollunga.")
    return {
        "job_role": "Sure! What type of job are you looking for?",
        "location": "Which city or area do you prefer?",
        "skills": "What skills do you have? (You can say 'skip' if unsure)",
        "experience_years": "Are you a fresher or do you have previous experience? If experienced, how many years?",
        "job_type": "Are you looking for full-time, part-time, or internship work?",
        "salary_expectation": "What monthly salary range do you expect? (Say 'skip' to continue)",
    }.get(slot, "Tell me about the job you are looking for.")


def _parse_slot_answer(slot: str, text: str) -> Any:
    """Parse short direct answers to the currently asked slot."""
    cleaned = text.strip()
    lower = cleaned.lower()

    if slot == "job_role":
        for phrase, canonical in ROLE_PHRASES:
            if phrase in lower:
                return canonical
        # Strip common filler words like "job", "velai", "role"
        role_clean = re.sub(r"\b(job|jobs|role|work|velai|வேலை)\b", "", cleaned, flags=re.IGNORECASE).strip(" .,-")
        return role_clean.title() if role_clean else None

    if slot == "location":
        for alias, canonical in CITY_ALIASES.items():
            if alias in lower:
                return canonical
        loc_clean = re.sub(r"\b(in|at|city|location|la|-la)\b", "", cleaned, flags=re.IGNORECASE).strip(" .,-")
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
        m = re.search(r"(\d+(?:\.\d+)?)", lower)
        if m:
            val = float(m.group(1))
            return int(val) if val.is_integer() else val
        return None

    if slot == "job_type":
        for alias, canonical in JOB_TYPE_ALIASES.items():
            if alias in lower:
                return canonical
        return None

    if slot == "salary_expectation":
        m = re.search(r"(\d[\d,]*)(k)?", lower)
        if m:
            val = int(m.group(1).replace(",", ""))
            if m.group(2) or val < 500:
                val *= 1000
            return val
        return None

    return None


class JobAgentOrchestrator:
    """Conversational JobSanthai AI Agent with slot-filling discovery and tool execution."""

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
        llm_out = await qwen_service.understand_query(
            text=message,
            preferred_language=preferred_language,
        )
        intent = llm_out["intent"]
        language = llm_out["language"]
        tool_name = llm_out["tool_call"]["name"]
        tool_args = dict(llm_out["tool_call"].get("arguments") or {})
        entities = dict(llm_out.get("entities") or {})

        lower_msg = message.lower().strip()
        next_context = dict(search_context or {})
        collected = dict(next_context.get("collected") or {})
        skipped_slots = set(next_context.get("skipped_slots") or [])
        last_asked_slot = next_context.get("awaiting_slot")

        # Explicit apply confirmation / cancellation
        lang_code = "ta" if language == "Tamil" else "en"
        is_yes = lower_msg in {"yes", "y", "ok", "sure", "confirm", "aam", "sari"} or "ஆம்" in lower_msg or "சரி" in lower_msg
        is_no = lower_msg in {"no", "n", "cancel", "illa", "vendam"} or "இல்லை" in lower_msg or "வேண்டாம்" in lower_msg

        if confirm_apply and pending_job_ids:
            tool_name = "apply_to_jobs"
            tool_args = {"job_ids": pending_job_ids, "apply_all": False, "confirmed": True, "language": lang_code}
        elif is_no and pending_job_ids:
            tool_name = "none"
            llm_out["reply"] = (
                "சரி, விண்ணப்பம் ரத்து செய்யப்பட்டது."
                if language == "Tamil"
                else ("Sari, apply cancel pannitten." if language == "Tanglish" else "Okay, application cancelled.")
            )
        elif is_yes and pending_job_ids:
            tool_name = "apply_to_jobs"
            tool_args = {"job_ids": pending_job_ids, "apply_all": False, "confirmed": True, "language": lang_code}
        elif "show more" in lower_msg or "more jobs" in lower_msg or "இன்னும்" in lower_msg:
            tool_name = "search_jobs"
            intent = "search_jobs"
            prev_offset = int(next_context.get("offset", 0))
            prev_limit = int(next_context.get("limit", 5))
            tool_args = {**collected, "offset": prev_offset + prev_limit, "limit": prev_limit}
        elif "job detail" in lower_msg or "details" in lower_msg or "விவரம்" in lower_msg:
            m = re.search(r"(\d+)", lower_msg)
            tool_name = "get_job_details"
            intent = "get_job_details"
            tool_args = {"job_id": int(m.group(1))} if m else {"title": entities.get("job_role") or message}
        elif tool_name == "apply_to_jobs":
            id_match = re.search(r"\bjob\s*#?\s*(\d+)\b", lower_msg)
            if id_match:
                tool_args["job_ids"] = [int(id_match.group(1))]
                tool_args["apply_all"] = False
            elif entities.get("job_role") and not tool_args.get("job_ids"):
                tool_args["job_title"] = entities["job_role"]
                tool_args["apply_all"] = False
            elif pending_job_ids and not tool_args.get("job_ids"):
                tool_args["job_ids"] = pending_job_ids
            tool_args["confirmed"] = bool(confirm_apply)
            tool_args["language"] = lang_code
        else:
            # Conversational Job Discovery Flow:
            # Triggered when user asks for jobs, answers a pending slot, or updates a preference
            is_discovery_turn = (
                tool_name == "search_jobs"
                or last_asked_slot is not None
                or "need a job" in lower_msg
                or "looking for a job" in lower_msg
                or "job venum" in lower_msg
                or "வேலை" in lower_msg
            )

            if is_discovery_turn and tool_name not in {
                "match_jobs",
                "get_application_status",
                "analyze_resume",
                "update_candidate_profile",
            }:
                intent = "search_jobs"
                # 1. Merge any entities extracted by NLP/Qwen (overwriting changed slots)
                for k in DISCOVERY_SLOTS:
                    val = entities.get(k)
                    if val not in (None, [], ""):
                        collected[k] = val
                        skipped_slots.discard(k)

                # 2. If user is answering the slot we just asked, parse direct answer or skip
                if last_asked_slot:
                    if lower_msg in SKIP_WORDS:
                        skipped_slots.add(last_asked_slot)
                    elif collected.get(last_asked_slot) in (None, [], ""):
                        parsed_val = _parse_slot_answer(last_asked_slot, message)
                        if parsed_val not in (None, [], ""):
                            collected[last_asked_slot] = parsed_val
                            skipped_slots.discard(last_asked_slot)

                # 3. Determine next missing slot (core: job_role, location, experience_years, job_type; optional: skills, salary_expectation)
                force_search_now = any(
                    p in lower_msg for p in ("show jobs", "search now", "find now", "வேலை காட்டு")
                )
                core_slots = ["job_role", "location", "experience_years", "job_type"]
                next_slot: Optional[str] = None
                if not force_search_now:
                    for s in core_slots:
                        if collected.get(s) in (None, [], "") and s not in skipped_slots:
                            next_slot = s
                            break

                if next_slot is not None:
                    # Ask one clear question at a time; do NOT search yet
                    tool_name = "none"
                    next_context = {
                        "collected": collected,
                        "skipped_slots": sorted(skipped_slots),
                        "awaiting_slot": next_slot,
                        "offset": 0,
                        "limit": 5,
                    }
                    llm_out["reply"] = _slot_question(next_slot, language)
                else:
                    # All required requirements collected -> search actual MySQL jobs!
                    tool_name = "search_jobs"
                    next_context["awaiting_slot"] = None
                    next_context["collected"] = collected
                    next_context["skipped_slots"] = sorted(skipped_slots)
                    tool_args = {**collected, "offset": 0, "limit": 5}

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
                next_context.update(
                    {
                        "collected": collected or tool_result.get("filters", {}),
                        "criteria": tool_result.get("filters", {}),
                        "offset": tool_result.get("offset", 0),
                        "limit": tool_result.get("limit", 5),
                    }
                )
            elif tool_name == "match_jobs":
                tool_result = tools.match_jobs(tool_args)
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
    ) -> str:
        if requires_conf:
            pjobs = tool_result.get("pending_jobs", [])
            summary = "; ".join(
                f"{j['title']} at {j['company']} ({j['city']})" for j in pjobs
            )
            if language == "Tamil":
                return f"இந்த வேலைகளுக்கு விண்ணப்பிக்கலாமா: {summary}? உறுதிப்படுத்த 'Yes' அல்லது 'ஆம்' எனத் தெரிவிக்கவும்."
            if language == "Tanglish":
                return f"Indha jobs-ku apply pannalama: {summary}? Confirm panna 'Yes' sollunga."
            return f"Confirm applying to: {summary}? Please reply Yes or No."

        if tool_name in ("search_jobs", "match_jobs"):
            count = tool_result.get("count", 0)
            total = tool_result.get("total_matches", count)
            if count == 0:
                if language == "Tamil":
                    return "தற்போது உங்கள் தேவைக்குப் பொருத்தமான வேலைகள் கிடைக்கவில்லை. வேறு பதவி அல்லது நகரத்தை முயற்சிக்கவும்."
                if language == "Tanglish":
                    return "Ippo ungal requirement-ku matching jobs illa. Vera role illa city try pannunga."
                return "No matching jobs were found for those requirements. Try another role or city."
            if language == "Tamil":
                return f"உங்கள் தேவைகளுக்கு ஏற்ற {count} வேலைகள் கண்டறியப்பட்டுள்ளன."
            if language == "Tanglish":
                return f"Ungal requirement-ku etha {count} matching jobs kidaichirukku."
            if total < 5:
                return f"Found {total} suitable matching job(s) for your requirements."
            return f"Great! Here are the top {count} matching jobs for your requirements."

        if tool_name == "get_job_details":
            job = tool_result.get("job")
            if not job:
                if language == "Tamil":
                    return "தேர்ந்தெடுக்கப்பட்ட வேலை விவரம் கிடைக்கவில்லை."
                if language == "Tanglish":
                    return "Neenga ketta job details kidaikala."
                return tool_result.get("message") or "Job not found."
            if language == "Tamil":
                return (
                    f"{job['title']} - {job['company']} ({job['city']}) • "
                    f"சம்பளம்: ₹{job['salary_min']}-₹{job['salary_max']}/மாதம் • "
                    f"அனுபவம்: {job['min_experience']} • திறன்கள்: {job['required_skills']}."
                )
            if language == "Tanglish":
                return (
                    f"{job['title']} at {job['company']} ({job['city']}) • "
                    f"Salary: ₹{job['salary_min']}-₹{job['salary_max']}/mo • "
                    f"Exp: {job['min_experience']} • Skills: {job['required_skills']}."
                )
            return (
                f"{job['title']} at {job['company']} ({job['city']}) • "
                f"₹{job['salary_min']}-₹{job['salary_max']}/mo • "
                f"Exp: {job['min_experience']} • Skills: {job['required_skills']}. "
                f"{job['description']}"
            )

        if tool_name == "apply_to_jobs":
            return tool_result.get("message") or base_reply

        if tool_name == "get_application_status":
            count = tool_result.get("count", 0)
            if language == "Tamil":
                return f"நீங்கள் இதுவரை {count} வேலைகளுக்கு விண்ணப்பித்துள்ளீர்கள்."
            if language == "Tanglish":
                return f"Neenga idhuvaraikum {count} jobs-ku apply pannirukkinga."
            return f"You have {count} submitted job application(s)."

        if tool_name == "update_candidate_profile" and tool_result.get("updated"):
            if language == "Tamil":
                return "உங்கள் சுயவிவரம் வெற்றிகரமாக புதுப்பிக்கப்பட்டது."
            if language == "Tanglish":
                return "Ungal profile update aayiduchu."
            return "Your candidate profile has been updated."

        return base_reply


agent_orchestrator = JobAgentOrchestrator()
