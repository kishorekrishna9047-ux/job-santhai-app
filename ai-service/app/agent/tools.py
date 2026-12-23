"""Controlled, validated AI Agent tools connected to MySQL and Java Spring Boot APIs."""

from __future__ import annotations

from typing import Any, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.schemas import (
    AnalyzeResumeInput,
    ApplyToJobsInput,
    GetApplicationStatusInput,
    GetJobDetailsInput,
    MatchJobsInput,
    SearchJobsInput,
    UpdateCandidateProfileInput,
)
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.application import Application
from app.models.candidate_profile import CandidateProfile
from app.models.job import Job
from app.models.job_match import AIJobMatch
from app.models.resume_analysis import ResumeAnalysis
from app.models.user import User
from app.services.job_matching_service import (
    MatchCriteria,
    search_and_rank_jobs,
)

logger = get_logger(__name__)


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    cleaned = text.lower().replace(",", " ").replace(";", " ").replace("/", " ")
    return {tok.strip() for tok in cleaned.split() if len(tok.strip()) >= 2}


def _score_job(
    job: Job,
    role: Optional[str] = None,
    city: Optional[str] = None,
    skills: Optional[list[str]] = None,
    salary: Optional[int] = None,
    job_type: Optional[str] = None,
) -> int:
    """Compute 0-100 relevance score for a Job against search or profile criteria."""
    score = 0
    # Skills (up to 35)
    req_tokens = _tokenize(job.required_skills)
    cand_tokens = set()
    for s in skills or []:
        cand_tokens |= _tokenize(s)
    if req_tokens and cand_tokens:
        hits = sum(
            1 for rt in req_tokens if any(ct in rt or rt in ct for ct in cand_tokens)
        )
        score += min(35, round((hits * 35.0) / len(req_tokens)))

    # Role (up to 25)
    if role:
        role_tokens = _tokenize(role)
        combined = f"{job.title or ''} {job.role_keywords or ''}".lower()
        if role_tokens:
            hits = sum(1 for rt in role_tokens if rt in combined)
            score += min(25, round((hits * 25.0) / len(role_tokens)))

    # Location (up to 20)
    if city and job.city:
        c, j = city.strip().lower(), job.city.strip().lower()
        if c == j or c in j or j in c:
            score += 20

    # Job type / shift (up to 10)
    if job_type:
        jt = job_type.strip().lower()
        if jt in (job.shift or "").lower() or jt in (job.job_type or "").lower():
            score += 10

    # Salary (up to 10)
    if salary is not None and job.salary_max is not None:
        if salary <= job.salary_max:
            score += 10
        elif salary <= job.salary_max * 1.2:
            score += 5

    return min(100, score)


def _job_to_dict(job: Job, match_score: int = 0, already_applied: bool = False) -> dict[str, Any]:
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
        "match_score": match_score,
        "already_applied": already_applied,
    }


class JobAgentTools:
    """Executes validated agent tools against shared MySQL and Java Spring Boot."""

    def __init__(
        self,
        db: Session,
        user_id: Optional[int],
        bearer_token: Optional[str] = None,
    ) -> None:
        self.db = db
        self.user_id = user_id
        self.bearer_token = bearer_token
        self.settings = get_settings()

    def _applied_job_ids(self) -> set[int]:
        if not self.user_id:
            return set()
        rows = self.db.execute(
            select(Application.job_id).where(Application.user_id == self.user_id)
        ).scalars().all()
        return set(rows)

    def search_jobs(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = SearchJobsInput(**raw_args)
        offset = int(raw_args.get("offset", 0) or 0)
        criteria = MatchCriteria(
            job_role=args.job_role,
            location=args.location,
            skills=args.skills,
            experience_years=args.experience_years,
            salary_expectation=args.salary_expectation,
            job_type=args.job_type,
            driving_licence=args.driving_licence,
        )
        result = search_and_rank_jobs(
            db=self.db,
            criteria=criteria,
            user_id=self.user_id,
            limit=args.limit,
            offset=offset,
        )
        result["filters"] = args.model_dump(exclude_none=True)
        return result

    def match_jobs(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = MatchJobsInput(**raw_args)
        if not self.user_id:
            return {"count": 0, "jobs": [], "message": "User authentication required for profile matching."}

        profile = self.db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == self.user_id)
        ).scalar_one_or_none()
        if not profile:
            return {"count": 0, "jobs": [], "message": "Candidate profile is empty. Please update your profile first."}

        skills = [s.strip() for s in (profile.skills or "").split(",") if s.strip()]
        exp_years = None
        if profile.experience:
            if "fresher" in profile.experience.lower():
                exp_years = 0.0
            else:
                import re
                m = re.search(r"(\d+(?:\.\d+)?)", profile.experience)
                if m:
                    exp_years = float(m.group(1))

        criteria = MatchCriteria(
            job_role=profile.role,
            location=profile.city,
            skills=skills,
            experience_years=exp_years,
            salary_expectation=profile.expected_salary,
            job_type=profile.shift,
            strict_role=False,
        )
        result = search_and_rank_jobs(
            db=self.db,
            criteria=criteria,
            user_id=self.user_id,
            limit=args.limit,
            offset=0,
        )

        # Record match scores in ai_job_matches without duplicating
        for job_dict in result["jobs"]:
            existing = self.db.execute(
                select(AIJobMatch).where(
                    AIJobMatch.user_id == self.user_id,
                    AIJobMatch.job_id == job_dict["id"],
                )
            ).scalar_one_or_none()
            if existing:
                existing.match_score = job_dict["match_score"]
                existing.match_reasoning = job_dict["match_explanation"]
            else:
                self.db.add(
                    AIJobMatch(
                        user_id=self.user_id,
                        job_id=job_dict["id"],
                        match_score=job_dict["match_score"],
                        match_reasoning=job_dict["match_explanation"],
                    )
                )
        self.db.commit()
        return result

    def get_job_details(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = GetJobDetailsInput(**raw_args)
        job: Optional[Job] = None
        if args.job_id is not None:
            job = self.db.execute(select(Job).where(Job.id == args.job_id)).scalar_one_or_none()
        elif args.title:
            job = self.db.execute(
                select(Job).where(Job.title.ilike(f"%{args.title}%"))
            ).scalars().first()

        if not job:
            return {"found": False, "job": None, "message": "Job not found."}

        applied = job.id in self._applied_job_ids()
        return {"found": True, "job": _job_to_dict(job, already_applied=applied)}

    async def apply_to_jobs(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = ApplyToJobsInput(**raw_args)
        if not self.user_id:
            return {"applied_count": 0, "skipped_count": 0, "message": "Authentication required to apply."}

        target_ids = list(args.job_ids)
        if not target_ids and args.job_title:
            matched_job = self.db.execute(
                select(Job).where(Job.title.ilike(f"%{args.job_title.strip()}%"))
            ).scalars().first()
            if matched_job:
                target_ids = [matched_job.id]

        if args.apply_all and not target_ids:
            matched = self.match_jobs({"limit": 5})
            target_ids = [j["id"] for j in matched.get("jobs", [])]

        if not target_ids:
            return {"applied_count": 0, "skipped_count": 0, "message": "No matching job found to apply."}

        # Fetch actual job details (title, company, city) from MySQL
        actual_jobs = self.db.execute(
            select(Job).where(Job.id.in_(target_ids))
        ).scalars().all()
        if not actual_jobs:
            return {"applied_count": 0, "skipped_count": 0, "message": "Selected job(s) not found in database."}

        actual_ids = [j.id for j in actual_jobs]
        pending_jobs = [
            {"id": j.id, "title": j.title, "company": j.company, "city": j.city}
            for j in actual_jobs
        ]

        # Explicit confirmation gate
        if not args.confirmed:
            return {
                "requires_confirmation": True,
                "pending_job_ids": actual_ids,
                "pending_jobs": pending_jobs,
                "applied_count": 0,
                "skipped_count": 0,
                "message": f"Confirmation required before applying to {len(actual_ids)} job(s).",
            }

        # Reuse Java Spring Boot /api/applications/apply-all when Bearer token is present
        if self.bearer_token:
            try:
                url = f"{self.settings.JAVA_BACKEND_URL.rstrip('/')}/api/applications/apply-all"
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        url,
                        json={"jobIds": actual_ids, "language": args.language},
                        headers={"Authorization": f"Bearer {self.bearer_token}"},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        return {
                            "requires_confirmation": False,
                            "applied_count": data.get("appliedCount", 0),
                            "skipped_count": data.get("skippedCount", 0),
                            "applied_job_ids": data.get("appliedJobIds", []),
                            "skipped_job_ids": data.get("skippedJobIds", []),
                            "applied_jobs": pending_jobs,
                            "source": "java_backend",
                            "message": data.get("message", "Applied successfully."),
                        }
            except Exception as exc:
                logger.warning("Java apply-all fallback to shared MySQL (%s)", type(exc).__name__)

        # Direct shared MySQL insert with duplicate guard
        applied_ids: list[int] = []
        skipped_ids: list[int] = []
        for jid in actual_ids:
            exists = self.db.execute(
                select(Application).where(
                    Application.user_id == self.user_id, Application.job_id == jid
                )
            ).scalar_one_or_none()
            if exists:
                skipped_ids.append(jid)
                continue
            self.db.add(Application(user_id=self.user_id, job_id=jid, status="PENDING"))
            applied_ids.append(jid)

        self.db.commit()
        return {
            "requires_confirmation": False,
            "applied_count": len(applied_ids),
            "skipped_count": len(skipped_ids),
            "applied_job_ids": applied_ids,
            "skipped_job_ids": skipped_ids,
            "applied_jobs": pending_jobs,
            "source": "mysql_shared",
            "message": f"Applied to {len(applied_ids)} job(s). ({len(skipped_ids)} already applied skipped.)",
        }

    def analyze_resume(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = AnalyzeResumeInput(**raw_args)
        if not self.user_id:
            return {"has_resume": False, "message": "Please login and upload your PDF/DOCX resume first."}

        latest = self.db.execute(
            select(ResumeAnalysis)
            .where(ResumeAnalysis.user_id == self.user_id)
            .order_by(ResumeAnalysis.created_at.desc())
        ).scalars().first()

        if not latest:
            return {
                "has_resume": False,
                "focus_role": args.focus_role,
                "message": "No uploaded resume found yet. Upload a PDF or DOCX resume to analyze it.",
            }

        return {
            "has_resume": True,
            "file_name": latest.file_name,
            "extracted_skills": latest.extracted_skills or [],
            "extracted_roles": latest.extracted_roles or [],
            "experience_years": latest.experience_years,
            "summary": latest.summary,
            "improvement_suggestions": latest.improvement_suggestions or [],
        }

    def get_application_status(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = GetApplicationStatusInput(**raw_args)
        if not self.user_id:
            return {"count": 0, "applications": [], "message": "Authentication required."}

        rows = self.db.execute(
            select(Application, Job)
            .join(Job, Application.job_id == Job.id)
            .where(Application.user_id == self.user_id)
            .order_by(Application.applied_at.desc())
            .limit(args.limit)
        ).all()

        apps = [
            {
                "application_id": app.id,
                "job_id": job.id,
                "job_title": job.title,
                "company": job.company,
                "city": job.city,
                "status": app.status,
                "applied_at": app.applied_at.isoformat() if app.applied_at else None,
            }
            for app, job in rows
        ]
        return {"count": len(apps), "applications": apps}

    def update_candidate_profile(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        args = UpdateCandidateProfileInput(**raw_args)
        if not self.user_id:
            return {"updated": False, "message": "Authentication required to update profile."}

        user_exists = self.db.execute(select(User.id).where(User.id == self.user_id)).scalar_one_or_none()
        if not user_exists:
            return {"updated": False, "message": "User not found."}

        profile = self.db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == self.user_id)
        ).scalar_one_or_none()

        if not profile:
            profile = CandidateProfile(user_id=self.user_id)
            self.db.add(profile)

        if args.role:
            profile.role = args.role.strip()
        if args.city:
            profile.city = args.city.strip()
        if args.skills is not None:
            if isinstance(args.skills, list):
                profile.skills = ", ".join(s.strip() for s in args.skills if s.strip())
            elif args.skills.strip():
                profile.skills = args.skills.strip()
        if args.experience:
            profile.experience = args.experience.strip()
        elif args.experience_years is not None:
            yrs = int(args.experience_years) if float(args.experience_years).is_integer() else args.experience_years
            profile.experience = "Fresher" if yrs == 0 else f"{yrs} years"
        if args.shift:
            profile.shift = args.shift.strip()
        if args.expected_salary is not None:
            profile.expected_salary = args.expected_salary

        self.db.commit()
        self.db.refresh(profile)
        return {
            "updated": True,
            "profile": {
                "role": profile.role,
                "city": profile.city,
                "skills": profile.skills,
                "experience": profile.experience,
                "shift": profile.shift,
                "expected_salary": profile.expected_salary,
            },
        }
