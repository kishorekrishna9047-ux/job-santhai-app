from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent.orchestrator import agent_orchestrator
from app.agent.tools import JobAgentTools
from app.core.security import AuthenticatedUser, resolve_optional_user
from app.db.session import get_db
from app.schemas.jobs import JobSearchRequest, JobSearchResponse

router = APIRouter(prefix="/jobs", tags=["AI Job Search & Matching"])


@router.post("/search", response_model=JobSearchResponse, summary="AI Natural-Language Job Search")
async def ai_job_search(
    payload: JobSearchRequest,
    db: Session = Depends(get_db),
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> dict:
    """Search and rank top 5 jobs from MySQL using NLP, Qwen2.5-7B, and intelligent matching."""
    resolved_user_id = (auth_user.user_id if auth_user else None) or payload.user_id
    bearer = auth_user.bearer_token if auth_user else None

    ctx = dict(payload.search_context or {})
    if payload.offset > 0:
        ctx["offset"] = payload.offset
    ctx["limit"] = payload.limit
    ctx["skip_interview"] = True

    agent_res = await agent_orchestrator.handle_message(
        db=db,
        message=payload.query,
        user_id=resolved_user_id,
        bearer_token=bearer,
        preferred_language=payload.language,
        search_context=ctx,
    )
    tool_res = agent_res.get("tool_result", {})
    return {
        "reply": agent_res["reply"],
        "intent": agent_res["intent"],
        "language": agent_res["language"],
        "total_matches": tool_res.get("total_matches", len(agent_res["jobs"])),
        "count": len(agent_res["jobs"]),
        "offset": tool_res.get("offset", payload.offset),
        "has_more": bool(tool_res.get("has_more", False)),
        "jobs": agent_res["jobs"],
        "extracted_criteria": tool_res.get("filters", {}),
        "search_context": agent_res.get("search_context") or {},
        "llm_used": agent_res["llm_used"],
        "fallback_reason": agent_res.get("fallback_reason"),
    }


@router.get("/match/{user_id}", summary="Intelligent Profile-Based Job Matching")
async def match_jobs_for_user(
    user_id: int,
    limit: int = 5,
    db: Session = Depends(get_db),
) -> dict:
    """Return top ranked jobs for a candidate profile with transparent score breakdown."""
    tools = JobAgentTools(db=db, user_id=user_id)
    return tools.match_jobs({"limit": limit})
