"""Intelligent, explainable job-matching engine querying MySQL `jobs`."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.job import Job


@dataclass
class MatchCriteria:
    job_role: Optional[str] = None
    location: Optional[str] = None
    skills: list[str] | None = None
    experience_years: Optional[float] = None
    salary_expectation: Optional[int] = None
    job_type: Optional[str] = None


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
    if criteria.location and job.city:
        c, j = criteria.location.strip().lower(), job.city.strip().lower()
        if c == j or c in j or j in c:
            location_score = 20
            reasons.append(f"Located in preferred city ({job.city})")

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

    # Optional job_type & salary notes (tie-breaker / context)
    if criteria.job_type:
        jt = criteria.job_type.strip().lower()
        if jt in (job.shift or "").lower() or jt in (job.job_type or "").lower():
            reasons.append(f"Matches {criteria.job_type} preference")
    if criteria.salary_expectation is not None and job.salary_max is not None:
        if criteria.salary_expectation <= job.salary_max:
            reasons.append(f"Within salary range (₹{job.salary_min}-₹{job.salary_max})")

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

    # Filter to positive matches when criteria were given; keep job_type filter strict if requested
    has_criteria = any(
        [
            criteria.job_role,
            criteria.location,
            criteria.skills,
            criteria.experience_years is not None,
            criteria.job_type,
        ]
    )
    if criteria.job_type:
        jt = criteria.job_type.strip().lower()
        type_filtered = [
            j
            for j in scored
            if jt in (j.get("job_type") or "").lower()
            or jt in (j.get("shift") or "").lower()
        ]
        if type_filtered:
            scored = type_filtered

    if has_criteria:
        # Never pad with unrelated jobs: require role/skill match when role or skills are specified
        if criteria.job_role or criteria.skills:
            ranked = [
                j
                for j in scored
                if j["score_breakdown"]["role"] > 0
                or j["score_breakdown"]["skills"] > 0
            ]
        else:
            ranked = [j for j in scored if j["match_score"] > 0]
    else:
        ranked = scored

    ranked.sort(key=lambda j: (-j["match_score"], j["id"]))
    total_matches = len(ranked)
    page = ranked[offset : offset + limit]

    return {
        "total_matches": total_matches,
        "count": len(page),
        "offset": offset,
        "limit": limit,
        "has_more": (offset + limit) < total_matches,
        "jobs": page,
    }
