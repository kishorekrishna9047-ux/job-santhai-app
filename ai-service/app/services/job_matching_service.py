"""Intelligent, explainable job-matching engine querying MySQL `jobs`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.job import Job
from scripts.train_nlp import CITY_ALIASES


@dataclass
class MatchCriteria:
    job_role: Optional[str] = None
    location: Optional[str] = None
    skills: list[str] | None = None
    experience_years: Optional[float] = None
    salary_expectation: Optional[int] = None
    job_type: Optional[str] = None
    driving_licence: Optional[str] = None
    strict_role: bool = True


def _normalize_city(city: str | None) -> Optional[str]:
    if not city:
        return None
    cleaned = city.strip().lower()
    if cleaned in {"anywhere", "any", "any city", "any location"}:
        return None
    return CITY_ALIASES.get(cleaned, city.strip().title())


GENERIC_ROLE_WORDS = {"developer", "engineer", "job", "jobs", "role", "work", "velai", "staff", "executive"}


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    cleaned = text.lower().replace(",", " ").replace(";", " ").replace("/", " ")
    return {tok.strip() for tok in cleaned.split() if len(tok.strip()) >= 2}


def _parse_experience_range(exp_text: str | None) -> tuple[float, float]:
    """Parse job min_experience like 'Fresher', '0-1 years', '1-2 years' into (min, max)."""
    if not exp_text:
        return (0.0, 10.0)
    lower = exp_text.lower()
    if "fresher" in lower:
        return (0.0, 1.0)
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", lower)]
    if len(nums) >= 2:
        return (nums[0], nums[1])
    if len(nums) == 1:
        return (nums[0], nums[0] + 2.0)
    return (0.0, 10.0)


def score_and_explain_job(
    job: Job,
    criteria: MatchCriteria,
    already_applied: bool = False,
) -> dict[str, Any]:
    """Compute transparent 0-100 match score with dimension breakdown and explanation."""
    reasons: list[str] = []

    # 1. Skill similarity (40 pts)
    req_tokens = _tokenize(job.required_skills)
    cand_tokens: set[str] = set()
    for s in criteria.skills or []:
        cand_tokens |= _tokenize(s)

    matched_skills: list[str] = []
    if req_tokens and cand_tokens:
        for rt in sorted(req_tokens):
            if any(ct in rt or rt in ct for ct in cand_tokens):
                matched_skills.append(rt)
        skill_score = min(40, round((len(matched_skills) * 40.0) / len(req_tokens)))
        if matched_skills:
            reasons.append(f"Skills match ({', '.join(matched_skills)})")
    else:
        skill_score = 0

    # 2. Job-role relevance (25 pts)
    role_score = 0
    if criteria.job_role:
        role_tokens = _tokenize(criteria.job_role)
        specific_tokens = role_tokens - GENERIC_ROLE_WORDS
        combined = f"{job.title or ''} {job.role_keywords or ''}".lower()
        if specific_tokens:
            hits = [rt for rt in specific_tokens if rt in combined]
            if hits:
                # Full role score based on all role tokens when specific domain token matches
                all_hits = [rt for rt in role_tokens if rt in combined]
                role_score = min(25, round((len(all_hits) * 25.0) / len(role_tokens)))
                reasons.append(f"Role aligns with '{job.title}'")
        elif role_tokens:
            hits = [rt for rt in role_tokens if rt in combined]
            role_score = min(25, round((len(hits) * 25.0) / len(role_tokens)))
            if hits:
                reasons.append(f"Role aligns with '{job.title}'")

    # 3. Location compatibility (20 pts)
    location_score = 0
    requested_city = _normalize_city(criteria.location)
    job_city = _normalize_city(job.city) or (job.city or "")
    location_mismatch = False
    if requested_city and job_city:
        c, j = requested_city.lower(), job_city.lower()
        if c == j or c in j or j in c:
            location_score = 20
            reasons.append(f"Located in preferred city ({job.city})")
        else:
            location_mismatch = True
            reasons.append(f"Located in {job.city} (requested {requested_city})")

    # 4. Experience compatibility (15 pts)
    exp_score = 0
    if criteria.experience_years is not None:
        min_exp, max_exp = _parse_experience_range(job.min_experience)
        cand_exp = float(criteria.experience_years)
        if min_exp <= cand_exp <= max_exp or (cand_exp == 0 and min_exp == 0):
            exp_score = 15
            reasons.append(f"Experience compatible ({job.min_experience})")
        elif cand_exp >= min_exp and cand_exp <= max_exp + 1.5:
            exp_score = 8
            reasons.append(f"Close experience match ({job.min_experience})")

    # 5. Job-type, Salary & Driving Licence context
    if criteria.job_type:
        jt = criteria.job_type.strip().lower()
        if jt in (job.shift or "").lower() or jt in (job.job_type or "").lower():
            reasons.append(f"Matches {criteria.job_type} preference")
    below_expected_salary = False
    meets_expected_salary = True
    if criteria.salary_expectation is not None and job.salary_max is not None:
        if criteria.salary_expectation <= job.salary_max:
            reasons.append(f"Meets expected salary (₹{job.salary_min:,}-₹{job.salary_max:,}/mo)")
        else:
            below_expected_salary = True
            meets_expected_salary = False
            reasons.append(
                f"Salary ₹{job.salary_min:,}-₹{job.salary_max:,}/mo is below expected ₹{criteria.salary_expectation:,}/mo"
            )

    if criteria.driving_licence and criteria.driving_licence.lower() not in {"none", "no"}:
        lic = criteria.driving_licence.strip()
        job_text = f"{job.title or ''} {job.required_skills or ''} {job.description or ''}".lower()
        if lic.lower() in job_text or "driving" in job_text or "driver" in job_text:
            reasons.append(f"Driving licence ({lic}) noted")

    total_score = min(100, skill_score + role_score + location_score + exp_score)
    explanation = "; ".join(reasons) if reasons else "General catalog match"

    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "city": job.city,
        "required_skills": job.required_skills,
        "min_experience": job.min_experience,
        "shift": job.shift,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "job_type": job.job_type,
        "description": job.description,
        "match_score": total_score,
        "score_breakdown": {
            "skills": skill_score,
            "role": role_score,
            "location": location_score,
            "experience": exp_score,
        },
        "match_reasons": reasons,
        "match_explanation": explanation,
        "already_applied": already_applied,
        "location_mismatch": location_mismatch,
        "below_expected_salary": below_expected_salary,
        "meets_expected_salary": meets_expected_salary,
    }


def search_and_rank_jobs(
    db: Session,
    criteria: MatchCriteria,
    user_id: Optional[int] = None,
    limit: int = 5,
    offset: int = 0,
) -> dict[str, Any]:
    """Query MySQL `jobs`, score against criteria, and return ranked page of top matches."""
    jobs = db.execute(select(Job)).scalars().all()

    applied_ids: set[int] = set()
    if user_id:
        applied_ids = set(
            db.execute(
                select(Application.job_id).where(Application.user_id == user_id)
            )
            .scalars()
            .all()
        )

    scored = [
        score_and_explain_job(job, criteria, already_applied=(job.id in applied_ids))
        for job in jobs
    ]

    # 1. Role & skill filtering: prioritize exact role matches; never return unrelated roles
    has_criteria = any(
        [
            criteria.job_role,
            criteria.location,
            criteria.skills,
            criteria.experience_years is not None,
            criteria.job_type,
        ]
    )
    role_exact_count = 0
    if criteria.job_role and criteria.strict_role:
        role_matched = [j for j in scored if j["score_breakdown"]["role"] > 0]
        role_exact_count = len(role_matched)
        if role_matched:
            ranked = role_matched
        elif criteria.skills:
            # Only related-skill fallback (e.g. Driving -> Delivery), never unrelated IT jobs
            ranked = [j for j in scored if j["score_breakdown"]["skills"] > 0]
        else:
            ranked = []
    elif criteria.job_role or criteria.skills:
        ranked = [
            j
            for j in scored
            if j["score_breakdown"]["role"] > 0
            or j["score_breakdown"]["skills"] > 0
        ]
    elif has_criteria:
        ranked = [j for j in scored if j["match_score"] > 0]
    else:
        ranked = scored

    # 2. Job-type prioritization (filter if exact matches exist)
    if criteria.job_type and ranked:
        jt = criteria.job_type.strip().lower()
        type_filtered = [
            j
            for j in ranked
            if jt in (j.get("job_type") or "").lower()
            or jt in (j.get("shift") or "").lower()
        ]
        if type_filtered:
            ranked = type_filtered

    # 3. Location prioritization: keep exact city matches when available;
    # only fall back to other cities if 0 exact-city matches exist (with explicit flag)
    requested_city = _normalize_city(criteria.location)
    exact_location_count = len(ranked)
    if requested_city and ranked:
        exact_loc = [j for j in ranked if not j.get("location_mismatch")]
        exact_location_count = len(exact_loc)
        if exact_loc:
            ranked = exact_loc

    # 4. Salary prioritization: jobs meeting expected salary come first
    exact_salary_count = len(ranked)
    if criteria.salary_expectation is not None and ranked:
        exact_sal = [j for j in ranked if j.get("meets_expected_salary", True)]
        exact_salary_count = len(exact_sal)

    ranked.sort(
        key=lambda j: (
            0 if not j.get("location_mismatch") else 1,
            0 if j.get("meets_expected_salary", True) else 1,
            -j["match_score"],
            j["id"],
        )
    )
    total_matches = len(ranked)
    page = ranked[offset : offset + limit]

    return {
        "total_matches": total_matches,
        "count": len(page),
        "offset": offset,
        "limit": limit,
        "has_more": (offset + limit) < total_matches,
        "requested_location": requested_city,
        "exact_location_count": exact_location_count,
        "requested_salary": criteria.salary_expectation,
        "exact_salary_count": exact_salary_count,
        "role_exact_count": role_exact_count,
        "jobs": page,
    }
