"""Authenticated candidate dashboard & profile endpoints backed by shared MySQL."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import AuthenticatedUser, resolve_optional_user
from app.db.session import get_db
from app.models.application import Application
from app.models.candidate_profile import CandidateProfile
from app.models.job import Job
from app.models.user import User

router = APIRouter(tags=["Candidate Dashboard & Profile"])


def _require_user(
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> AuthenticatedUser:
    if not auth_user or not auth_user.user_id:
        raise AppException(
            "Authentication required.", status_code=401, error="Unauthorized"
        )
    return auth_user


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    preferred_language: Optional[str] = Field(default=None, pattern="^(en|ta)$")
    role: Optional[str] = Field(default=None, max_length=150)
    city: Optional[str] = Field(default=None, max_length=100)
    skills: Optional[str] = None


ALLOWED_APPLICATION_STATUSES = {
    "APPLIED",
    "PENDING",
    "UNDER_REVIEW",
    "SHORTLISTED",
    "INTERVIEW_SCHEDULED",
    "SELECTED",
    "REJECTED",
}


class ApplicationStatusUpdateRequest(BaseModel):
    status: str = Field(..., min_length=3, max_length=30)


@router.get("/applications/my", summary="Get Logged-In User's Applications")
async def get_my_applications(
    db: Session = Depends(get_db),
    auth_user: AuthenticatedUser = Depends(_require_user),
) -> dict:
    """Fetch real applications and summary counts for the authenticated user only."""
    rows = db.execute(
        select(Application, Job)
        .outerjoin(Job, Application.job_id == Job.id)
        .where(Application.user_id == auth_user.user_id)
        .order_by(Application.applied_at.desc())
    ).all()

    apps: list[dict] = []
    counts = {"total": 0, "selected": 0, "pending": 0, "shortlisted": 0, "rejected": 0}

    for app, job in rows:
        status_norm = (app.status or "PENDING").upper()
        counts["total"] += 1
        if status_norm == "SELECTED":
            counts["selected"] += 1
        elif status_norm == "SHORTLISTED":
            counts["shortlisted"] += 1
        elif status_norm == "REJECTED":
            counts["rejected"] += 1
        else:
            counts["pending"] += 1

        apps.append(
            {
                "application_id": app.id,
                "job_id": job.id if job else app.job_id,
                "title": job.title if job else f"Job #{app.job_id} (Unavailable)",
                "company": job.company if job else "Unavailable",
                "city": job.city if job else "-",
                "salary_min": (job.salary_min or 0) if job else 0,
                "salary_max": (job.salary_max or 0) if job else 0,
                "shift": (job.shift or "") if job else "",
                "job_type": (job.job_type or "") if job else "",
                "required_skills": (job.required_skills or "") if job else "",
                "min_experience": (job.min_experience or "") if job else "",
                "description": (job.description or "") if job else "This job listing is no longer active.",
                "status": status_norm,
                "applied_at": app.applied_at.isoformat() if app.applied_at else None,
            }
        )

    return {"summary": counts, "applications": apps}


@router.patch("/applications/{application_id}/status", summary="Update Application Status")
async def update_application_status(
    application_id: int,
    payload: ApplicationStatusUpdateRequest,
    db: Session = Depends(get_db),
    auth_user: AuthenticatedUser = Depends(_require_user),
) -> dict:
    """Persist an application status update in MySQL."""
    new_status = payload.status.strip().upper().replace(" ", "_")
    if new_status not in ALLOWED_APPLICATION_STATUSES:
        raise AppException(
            f"Invalid status '{payload.status}'. Allowed: {sorted(ALLOWED_APPLICATION_STATUSES)}",
            status_code=400,
            error="Bad Request",
        )
    app_row = db.execute(
        select(Application).where(Application.id == application_id)
    ).scalar_one_or_none()
    if not app_row:
        raise AppException("Application not found.", status_code=404, error="Not Found")

    app_row.status = new_status
    db.commit()
    db.refresh(app_row)
    return {
        "updated": True,
        "application_id": app_row.id,
        "job_id": app_row.job_id,
        "user_id": app_row.user_id,
        "status": app_row.status,
    }


@router.get("/profile/me", summary="Get Logged-In User's Profile")
async def get_my_profile(
    db: Session = Depends(get_db),
    auth_user: AuthenticatedUser = Depends(_require_user),
) -> dict:
    user = db.execute(
        select(User).where(User.id == auth_user.user_id)
    ).scalar_one_or_none()
    if not user:
        raise AppException("User not found.", status_code=404, error="Not Found")

    profile = db.execute(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    ).scalar_one_or_none()

    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "preferred_language": user.preferred_language,
        "role": profile.role if profile else None,
        "city": profile.city if profile else None,
        "skills": profile.skills if profile else None,
        "experience": profile.experience if profile else None,
        "shift": profile.shift if profile else None,
        "expected_salary": profile.expected_salary if profile else None,
    }


@router.put("/profile/me", summary="Update Logged-In User's Profile")
async def update_my_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    auth_user: AuthenticatedUser = Depends(_require_user),
) -> dict:
    user = db.execute(
        select(User).where(User.id == auth_user.user_id)
    ).scalar_one_or_none()
    if not user:
        raise AppException("User not found.", status_code=404, error="Not Found")

    if payload.name:
        user.name = payload.name.strip()
    if payload.preferred_language:
        user.preferred_language = payload.preferred_language

    profile = db.execute(
        select(CandidateProfile).where(CandidateProfile.user_id == user.id)
    ).scalar_one_or_none()
    if not profile:
        profile = CandidateProfile(user_id=user.id)
        db.add(profile)

    if payload.role is not None:
        profile.role = payload.role.strip() or None
    if payload.city is not None:
        profile.city = payload.city.strip() or None
    if payload.skills is not None:
        profile.skills = payload.skills.strip() or None

    db.commit()
    db.refresh(user)
    db.refresh(profile)

    return {
        "updated": True,
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "preferred_language": user.preferred_language,
        "role": profile.role,
        "city": profile.city,
        "skills": profile.skills,
    }
