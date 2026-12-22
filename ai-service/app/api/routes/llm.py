from fastapi import APIRouter

from app.schemas.llm import LLMQueryRequest, LLMQueryResponse
from app.services.qwen_service import qwen_service

router = APIRouter(prefix="/llm", tags=["LLM (Qwen2.5-7B)"])


@router.post(
    "/understand",
    response_model=LLMQueryResponse,
    summary="Understand Query via Phase 3 NLP + Qwen2.5-7B",
)
async def understand_query(payload: LLMQueryRequest) -> dict:
    """Combine trained NLP extraction with Qwen2.5-7B-Instruct reasoning and tool planning."""
    return await qwen_service.understand_query(
        text=payload.text,
        preferred_language=payload.preferred_language,
    )
