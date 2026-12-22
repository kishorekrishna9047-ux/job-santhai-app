from typing import Optional
from pydantic import BaseModel, Field


class NLPParseRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000, description="User query in English, Tamil, or Tanglish")


class NLPConfidenceScores(BaseModel):
    intent: float = Field(..., ge=0.0, le=1.0)
    language: float = Field(..., ge=0.0, le=1.0)
    entities: float = Field(..., ge=0.0, le=1.0)


class NLPParseResponse(BaseModel):
    intent: str
    job_role: Optional[str] = None
    location: Optional[str] = None
    experience_years: Optional[float] = None
    skills: list[str] = Field(default_factory=list)
    salary_expectation: Optional[int] = None
    job_type: Optional[str] = None
    language: str
    confidence: NLPConfidenceScores
    raw_text: str
