from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent.orchestrator import ALLOWED_TOOLS, agent_orchestrator
from app.agent.schemas import AgentChatRequest, AgentChatResponse
from app.core.exceptions import AppException
from app.core.security import AuthenticatedUser, resolve_optional_user
from app.db.session import get_db

router = APIRouter(prefix="/agent", tags=["AI Agent"])


@router.post("/chat", response_model=AgentChatResponse, summary="AI Agent Chat & Tool Execution")
async def agent_chat(
    payload: AgentChatRequest,
    db: Session = Depends(get_db),
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> dict:
    """Process a user message through NLP, Qwen2.5-7B, and controlled AI Agent tools."""
    resolved_user_id = (auth_user.user_id if auth_user else None) or payload.user_id
    bearer = auth_user.bearer_token if auth_user else None
    return await agent_orchestrator.handle_message(
        db=db,
        message=payload.message,
        user_id=resolved_user_id,
        bearer_token=bearer,
        session_id=payload.session_id,
        preferred_language=payload.language,
        confirm_apply=payload.confirm_apply,
        pending_job_ids=payload.pending_job_ids,
        search_context=payload.search_context,
    )


@router.get("/tools", summary="List Available AI Agent Tools")
async def list_agent_tools() -> dict:
    """Return the registered tools available to the JobSanthai Python AI Agent."""
    return {"tools": sorted(t for t in ALLOWED_TOOLS if t != "none")}


@router.get("/auth-check", summary="Verify Shared JWT Authentication")
async def auth_check(
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> dict:
    """Verify that a Java-issued Bearer JWT is accepted by FastAPI."""
    if not auth_user:
        raise AppException("Missing Authorization header", status_code=401, error="Unauthorized")
    return {"authenticated": True, "user_id": auth_user.user_id, "email": auth_user.email}
