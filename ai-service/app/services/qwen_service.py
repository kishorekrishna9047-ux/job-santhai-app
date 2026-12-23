"""Qwen2.5-7B-Instruct LLM service via Ollama with Phase 3 NLP integration and fallback."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.services.nlp_service import nlp_service
from app.services.prompts import SYSTEM_PROMPT, build_understanding_prompt

logger = get_logger(__name__)

INTENT_TO_TOOL: dict[str, str] = {
    "search_jobs": "search_jobs",
    "match_jobs": "match_jobs",
    "get_job_details": "get_job_details",
    "update_profile": "update_candidate_profile",
    "analyze_resume": "analyze_resume",
    "apply_job": "apply_to_jobs",
    "check_status": "get_application_status",
    "greeting": "none",
    "general_help": "none",
}


class QwenService:
    """Calls local Ollama Qwen2.5-7B-Instruct and falls back cleanly to Phase 3 NLP."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def check_ollama_health(self) -> dict[str, Any]:
        """Check whether Ollama is reachable and whether the configured model is pulled."""
        url = f"{self.settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            target = self.settings.OLLAMA_MODEL
            model_available = any(
                m == target or m.startswith(f"{target.split(':')[0]}:")
                for m in models
            )
            return {
                "status": "ok",
                "ollama_reachable": True,
                "configured_model": target,
                "model_available": model_available,
                "installed_models": models,
            }
        except Exception as exc:
            logger.warning("Ollama health check failed: %s", type(exc).__name__)
            return {
                "status": "error",
                "ollama_reachable": False,
                "configured_model": self.settings.OLLAMA_MODEL,
                "model_available": False,
                "installed_models": [],
                "detail": str(exc),
            }

    async def understand_query(
        self, text: str, preferred_language: str | None = None
    ) -> dict[str, Any]:
        """Run Phase 3 NLP, enrich with Qwen2.5-7B via Ollama, and plan agent tool call."""
        nlp_result = nlp_service.parse_query(text)
        user_prompt = build_understanding_prompt(text, nlp_result, preferred_language)

        url = f"{self.settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.OLLAMA_MODEL,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.settings.OLLAMA_TIMEOUT_SEC
            ) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                body = resp.json()

            raw_content = body.get("message", {}).get("content", "")
            parsed = self._parse_json_response(raw_content)
            return self._normalize_llm_output(parsed, nlp_result)

        except httpx.TimeoutException:
            logger.warning("Ollama request timed out after %ss", self.settings.OLLAMA_TIMEOUT_SEC)
            return self._build_fallback(
                nlp_result, f"Ollama timeout after {self.settings.OLLAMA_TIMEOUT_SEC}s"
            )
        except httpx.HTTPStatusError as exc:
            detail = f"Ollama HTTP {exc.response.status_code}"
            logger.warning("%s: %s", detail, exc.response.text[:200])
            return self._build_fallback(nlp_result, detail)
        except Exception as exc:
            logger.warning("Ollama inference unavailable (%s); using NLP fallback", type(exc).__name__)
            return self._build_fallback(nlp_result, f"Ollama unavailable: {type(exc).__name__}")

    @staticmethod
    def _parse_json_response(raw_text: str) -> dict[str, Any]:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned).strip()
        return json.loads(cleaned)

    def _normalize_llm_output(
        self, llm_json: dict[str, Any], nlp_result: dict[str, Any]
    ) -> dict[str, Any]:
        intent = llm_json.get("intent") or nlp_result["intent"]
        language = llm_json.get("language") or nlp_result["language"]
        raw_entities = llm_json.get("entities") or {}

        nlp_role = nlp_result.get("job_role")
        llm_role = raw_entities.get("job_role")
        # Trust deterministic NLP role if it matched a canonical role (prevents Qwen from misclassifying e.g. Driver -> IT)
        resolved_role = nlp_role if nlp_role else llm_role

        entities = {
            "job_role": resolved_role,
            "location": nlp_result.get("location") or raw_entities.get("location"),
            "experience_years": (
                raw_entities.get("experience_years")
                if raw_entities.get("experience_years") is not None
                else nlp_result.get("experience_years")
            ),
            "skills": raw_entities.get("skills") or nlp_result.get("skills") or [],
            "salary_expectation": (
                raw_entities.get("salary_expectation")
                if raw_entities.get("salary_expectation") is not None
                else nlp_result.get("salary_expectation")
            ),
            "job_type": raw_entities.get("job_type") or nlp_result.get("job_type"),
        }

        raw_tool = llm_json.get("tool_call") or {}
        tool_name = raw_tool.get("name") or INTENT_TO_TOOL.get(intent, "none")
        tool_args = raw_tool.get("arguments")
        if not isinstance(tool_args, dict):
            tool_args = self._default_tool_args(tool_name, entities)

        reply = (llm_json.get("reply") or "").strip() or self._default_reply(
            intent, language, entities
        )

        return {
            "intent": intent,
            "language": language,
            "entities": entities,
            "tool_call": {"name": tool_name, "arguments": tool_args},
            "reply": reply,
            "nlp_parse": nlp_result,
            "llm_used": True,
            "model": self.settings.OLLAMA_MODEL,
            "fallback_reason": None,
        }

    def _build_fallback(
        self, nlp_result: dict[str, Any], reason: str
    ) -> dict[str, Any]:
        intent = nlp_result["intent"]
        language = nlp_result["language"]
        entities = {
            "job_role": nlp_result.get("job_role"),
            "location": nlp_result.get("location"),
            "experience_years": nlp_result.get("experience_years"),
            "skills": nlp_result.get("skills") or [],
            "salary_expectation": nlp_result.get("salary_expectation"),
            "job_type": nlp_result.get("job_type"),
        }
        tool_name = INTENT_TO_TOOL.get(intent, "none")
        return {
            "intent": intent,
            "language": language,
            "entities": entities,
            "tool_call": {
                "name": tool_name,
                "arguments": self._default_tool_args(tool_name, entities),
            },
            "reply": self._default_reply(intent, language, entities),
            "nlp_parse": nlp_result,
            "llm_used": False,
            "model": self.settings.OLLAMA_MODEL,
            "fallback_reason": reason,
        }

    @staticmethod
    def _default_tool_args(tool_name: str, entities: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "search_jobs":
            return {k: v for k, v in entities.items() if v not in (None, [])}
        if tool_name == "update_candidate_profile":
            return {
                "role": entities.get("job_role"),
                "city": entities.get("location"),
                "skills": entities.get("skills"),
                "experience_years": entities.get("experience_years"),
                "shift": entities.get("job_type"),
                "expected_salary": entities.get("salary_expectation"),
            }
        if tool_name == "match_jobs":
            return {"limit": 5}
        if tool_name == "get_job_details":
            return {"title": entities.get("job_role")}
        if tool_name == "analyze_resume":
            return {"focus_role": entities.get("job_role")}
        if tool_name in ("apply_to_job", "apply_to_jobs"):
            return {"apply_all": True}
        return {}

    @staticmethod
    def _default_reply(
        intent: str, language: str, entities: dict[str, Any]
    ) -> str:
        role = entities.get("job_role") or "matching"
        loc = entities.get("location")
        if language == "Tamil":
            if intent == "search_jobs":
                return f"{loc or 'உங்கள் பகுதி'} பகுதியில் {role} வேலைகளைத் தேடுகிறேன்."
            return "உங்கள் கோரிக்கையைப் புரிந்துகொண்டேன். தொடர்ந்து உதவுகிறேன்."
        if language == "Tanglish":
            if intent == "search_jobs":
                return f"{loc or 'Ungal area'}-la {role} jobs-ah theduren."
            return "Ungal request purinjiduchu, udane help panren."
        if intent == "search_jobs":
            return f"Searching for {role} jobs{f' in {loc}' if loc else ''}."
        return "I understood your request and am ready to help."


qwen_service = QwenService()
