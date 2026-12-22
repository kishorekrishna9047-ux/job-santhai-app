from typing import Any, Optional
from pydantic import BaseModel, Field


class JobSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    user_id: Optional[int] = Field(default=None, ge=1)
    limit: int = Field(default=5, ge=1, le=20)
    offset: int = Field(default=0, ge=0)
    language: Optional[str] = Field(default=None)
    search_context: Optional[dict[str, Any]] = Field(default=None)


class JobSearchResponse(BaseModel):
    reply: str
    intent: str
    language: str
    total_matches: int
    count: int
    offset: int
    has_more: bool
    jobs: list[dict[str, Any]] = Field(default_factory=list)
    extracted_criteria: dict[str, Any] = Field(default_factory=dict)
    search_context: dict[str, Any] = Field(default_factory=dict)
    llm_used: bool
    fallback_reason: Optional[str] = None
