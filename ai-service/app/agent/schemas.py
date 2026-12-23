"""Pydantic input/output schemas for Phase 5 AI Agent and its 7 tools."""

from typing import Any, Optional
from pydantic import BaseModel, Field


class SearchJobsInput(BaseModel):
    job_role: Optional[str] = None
    location: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    experience_years: Optional[float] = Field(default=None, ge=0)
    salary_expectation: Optional[int] = Field(default=None, ge=0)
    job_type: Optional[str] = None
    driving_licence: Optional[str] = None
    limit: int = Field(default=5, ge=1, le=20)


class MatchJobsInput(BaseModel):
    limit: int = Field(default=5, ge=1, le=20)


class GetJobDetailsInput(BaseModel):
    job_id: Optional[int] = Field(default=None, ge=1)
    title: Optional[str] = None


class ApplyToJobsInput(BaseModel):
    job_ids: list[int] = Field(default_factory=list)
    job_title: Optional[str] = None
    apply_all: bool = False
    confirmed: bool = False
    language: str = "en"


class AnalyzeResumeInput(BaseModel):
    focus_role: Optional[str] = None


class GetApplicationStatusInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)


class UpdateCandidateProfileInput(BaseModel):
    role: Optional[str] = None
    city: Optional[str] = None
    skills: Optional[list[str] | str] = None
    experience: Optional[str] = None
    experience_years: Optional[float] = Field(default=None, ge=0)
    shift: Optional[str] = None
    expected_salary: Optional[int] = Field(default=None, ge=0)


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    user_id: Optional[int] = Field(default=None, ge=1, description="Optional user ID when not using JWT")
    session_id: Optional[int] = Field(default=None, ge=1)
    language: Optional[str] = Field(default=None, description="Optional 'en' or 'ta'")
    confirm_apply: bool = Field(default=False, description="Explicit user confirmation to submit job applications")
    pending_job_ids: list[int] = Field(default_factory=list, description="Job IDs awaiting user apply confirmation")
    search_context: Optional[dict[str, Any]] = Field(default=None, description="Previous search criteria/offset for follow-up queries")


class AgentChatResponse(BaseModel):
    reply: str
    intent: str
    language: str
    tool_used: str
    tool_status: str
    tool_result: dict[str, Any] = Field(default_factory=dict)
    jobs: list[dict[str, Any]] = Field(default_factory=list)
    requires_confirmation: bool = False
    confirmation_action: Optional[str] = None
    pending_job_ids: list[int] = Field(default_factory=list)
    pending_jobs: list[dict[str, Any]] = Field(default_factory=list)
    search_context: Optional[dict[str, Any]] = None
    llm_used: bool
    fallback_reason: Optional[str] = None
