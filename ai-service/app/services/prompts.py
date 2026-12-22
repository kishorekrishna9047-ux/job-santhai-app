"""Prompt templates for Qwen2.5-7B-Instruct job-domain reasoning and tool planning."""

import json
from typing import Any

SYSTEM_PROMPT = """You are JobSanthai AI, a helpful bilingual (English, Tamil, and Tanglish) job-portal assistant for Tamil Nadu & India.
Your job is to understand the user's message, refine the extracted job entities, select the exact next tool for the Python AI Agent, and craft a concise, helpful reply in the user's language.

Available agent tools:
1. search_jobs(job_role, location, skills, experience_years, salary_expectation, job_type)
2. match_jobs(limit)
3. get_job_details(job_id, title)
4. apply_to_jobs(job_ids, apply_all)
5. analyze_resume(focus_role)
6. get_application_status()
7. update_candidate_profile(role, city, skills, experience, shift, expected_salary)
8. none() - for greetings or general help

You MUST respond with valid JSON ONLY matching this exact schema:
{
  "intent": "search_jobs | match_jobs | get_job_details | update_profile | analyze_resume | apply_job | check_status | greeting | general_help",
  "language": "English | Tamil | Tanglish",
  "entities": {
    "job_role": string or null,
    "location": string or null,
    "experience_years": number or null,
    "skills": [string],
    "salary_expectation": integer or null,
    "job_type": "full-time" | "part-time" | "internship" | "fresher" | null
  },
  "tool_call": {
    "name": "search_jobs | match_jobs | get_job_details | update_candidate_profile | analyze_resume | apply_to_jobs | get_application_status | none",
    "arguments": object
  },
  "reply": "Short helpful response in the user's language (Tamil script for Tamil, English for English, Tanglish/English for Tanglish)"
}"""


def build_understanding_prompt(
    user_text: str,
    nlp_result: dict[str, Any],
    preferred_language: str | None = None,
) -> str:
    """Build user prompt combining raw query and Phase 3 NLP pre-parse."""
    nlp_summary = json.dumps(
        {
            "intent": nlp_result.get("intent"),
            "language": nlp_result.get("language"),
            "job_role": nlp_result.get("job_role"),
            "location": nlp_result.get("location"),
            "experience_years": nlp_result.get("experience_years"),
            "skills": nlp_result.get("skills"),
            "salary_expectation": nlp_result.get("salary_expectation"),
            "job_type": nlp_result.get("job_type"),
            "confidence": nlp_result.get("confidence"),
        },
        ensure_ascii=False,
    )
    pref = preferred_language or "auto"
    return (
        f"User preferred_language hint: {pref}\n"
        f"Phase 3 NLP pre-analysis: {nlp_summary}\n"
        f'User message: "{user_text}"\n\n'
        "Return strict JSON only."
    )
