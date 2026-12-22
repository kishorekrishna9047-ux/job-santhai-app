from typing import Any, Optional
from pydantic import BaseModel

from app.agent.schemas import AgentChatResponse
from app.schemas.nlp import NLPParseResponse


class VoiceTranscribeResponse(BaseModel):
    transcript: str
    detected_language: str
    language_probability: float
    duration_sec: float
    nlp_parse: NLPParseResponse


class VoiceAgentResponse(BaseModel):
    transcript: str
    detected_language: str
    language_probability: float
    duration_sec: float
    agent_response: AgentChatResponse


class TTSRequest(BaseModel):
    text: str
    language: str = "en"
