from typing import Any, Optional
from pydantic import BaseModel, Field

from app.schemas.nlp import NLPParseResponse


class LLMQueryRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    preferred_language: Optional[str] = Field(default=None, description="Optional 'en' or 'ta'")


class ExtractedEntities(BaseModel):
    job_role: Optional[str] = None
    location: Optional[str] = None
    experience_years: Optional[float] = None
    skills: list[str] = Field(default_factory=list)
    salary_expectation: Optional[int] = None
    job_type: Optional[str] = None


class PlannedToolCall(BaseModel):
    name: str = Field(..., description="Target Phase 5 agent tool name")
    arguments: dict[str, Any] = Field(default_factory=dict)


class LLMQueryResponse(BaseModel):
    intent: str
    language: str
    entities: ExtractedEntities
    tool_call: PlannedToolCall
    reply: str
    nlp_parse: NLPParseResponse
    llm_used: bool
    model: str
    fallback_reason: Optional[str] = None
