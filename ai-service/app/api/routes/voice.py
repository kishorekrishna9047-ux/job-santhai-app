from typing import Optional
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.agent.orchestrator import agent_orchestrator
from app.core.logging import get_logger
from app.core.security import AuthenticatedUser, resolve_optional_user
from app.db.session import get_db
from app.models.voice_transcript import VoiceTranscript
from app.schemas.voice import TTSRequest, VoiceAgentResponse, VoiceTranscribeResponse
from app.services.nlp_service import nlp_service
from app.services.tts_service import synthesize_bilingual_mp3
from app.services.whisper_service import whisper_service

logger = get_logger(__name__)
router = APIRouter(prefix="/voice", tags=["Voice (Whisper STT)"])


def _save_transcript(
    db: Session,
    user_id: Optional[int],
    stt: dict,
) -> None:
    if not user_id or not stt.get("transcript"):
        return
    try:
        db.add(
            VoiceTranscript(
                user_id=user_id,
                detected_language=stt["detected_language"][:10],
                transcript_text=stt["transcript"],
                audio_duration_sec=stt["duration_sec"],
            )
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Failed to persist voice_transcripts: %s", type(exc).__name__)


@router.post(
    "/transcribe",
    response_model=VoiceTranscribeResponse,
    summary="Transcribe Audio (EN/TA) & Run NLP Parse",
)
async def transcribe_voice(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    user_id: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> dict:
    """Transcribe uploaded audio via faster-whisper and parse with Phase 3 NLP."""
    resolved_user_id = (auth_user.user_id if auth_user else None) or user_id
    stt = await whisper_service.transcribe_upload(file=file, language_hint=language)
    _save_transcript(db, resolved_user_id, stt)

    text_for_nlp = stt["transcript"] or "help"
    nlp_parse = nlp_service.parse_query(text_for_nlp)
    return {
        **stt,
        "nlp_parse": nlp_parse,
    }


@router.post(
    "/agent",
    response_model=VoiceAgentResponse,
    summary="Voice-to-AI-Agent Job Search",
)
async def voice_to_agent(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    user_id: Optional[int] = Form(default=None),
    confirm_apply: bool = Form(default=False),
    pending_job_ids: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    auth_user: Optional[AuthenticatedUser] = Depends(resolve_optional_user),
) -> dict:
    """Transcribe audio with Whisper and forward to NLP -> Qwen -> AI Agent -> Job Search."""
    resolved_user_id = (auth_user.user_id if auth_user else None) or user_id
    bearer = auth_user.bearer_token if auth_user else None

    stt = await whisper_service.transcribe_upload(file=file, language_hint=language)
    _save_transcript(db, resolved_user_id, stt)

    parsed_pending_ids: list[int] = []
    if pending_job_ids:
        for part in pending_job_ids.split(","):
            part = part.strip()
            if part.isdigit():
                parsed_pending_ids.append(int(part))

    query_text = stt["transcript"] or "help"
    # Let NLP & Qwen auto-detect Tamil / English / Tanglish from the transcript itself
    agent_res = await agent_orchestrator.handle_message(
        db=db,
        message=query_text,
        user_id=resolved_user_id,
        bearer_token=bearer,
        preferred_language=None,
        confirm_apply=confirm_apply,
        pending_job_ids=parsed_pending_ids,
    )
    return {
        **stt,
        "agent_response": agent_res,
    }


@router.post(
    "/tts",
    summary="Synthesize Complete Bilingual Tamil+English Speech (MP3)",
)
async def synthesize_tts(payload: TTSRequest) -> Response:
    """Synthesize Tamil, English, or mixed Tamil+English text into MP3 audio."""
    mp3_bytes = await synthesize_bilingual_mp3(
        text=payload.text,
        language=payload.language,
    )
    return Response(content=mp3_bytes, media_type="audio/mpeg")
