"""Local Speech-to-Text service powered by faster-whisper."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional

from fastapi import UploadFile

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm"}


class WhisperService:
    """Lazy-loads faster-whisper and transcribes uploaded English/Tamil audio."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info(
                "Loading faster-whisper model '%s' on device='%s' (%s)",
                self.settings.WHISPER_MODEL,
                self.settings.WHISPER_DEVICE,
                self.settings.WHISPER_COMPUTE_TYPE,
            )
            self._model = WhisperModel(
                self.settings.WHISPER_MODEL,
                device=self.settings.WHISPER_DEVICE,
                compute_type=self.settings.WHISPER_COMPUTE_TYPE,
            )
        return self._model

    async def transcribe_upload(
        self,
        file: UploadFile,
        language_hint: Optional[str] = None,
    ) -> dict[str, Any]:
        """Validate uploaded audio, transcribe locally with faster-whisper, and clean up temp file."""
        filename = file.filename or "audio.wav"
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise AppException(
                message=f"Unsupported audio format '{ext}'. Supported: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}",
                status_code=400,
                error="Unsupported Media Type",
            )

        content = await file.read()
        if not content:
            raise AppException(
                message="Uploaded audio file is empty.",
                status_code=400,
                error="Bad Request",
            )

        max_bytes = self.settings.MAX_AUDIO_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise AppException(
                message=f"Audio file exceeds {self.settings.MAX_AUDIO_SIZE_MB} MB limit.",
                status_code=413,
                error="Payload Too Large",
            )

        lang = language_hint.strip().lower() if language_hint else None
        if lang in {"", "auto", "detect"} or lang not in {"en", "ta"}:
            # Let Whisper automatically detect Tamil vs English instead of forcing English
            lang = None

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(content)
                tmp_path = tmp.name

            model = self._get_model()
            segments, info = model.transcribe(
                tmp_path,
                language=lang,
                task="transcribe",
                beam_size=5,
                vad_filter=True,
                initial_prompt=(
                    "JobSanthai job search in English, Tamil, and Tanglish: "
                    "driver, cook, developer, Trichy, Chennai, Madurai, "
                    "வேலை வேண்டும், டிரைவர், சமையல், venum."
                ),
            )
            transcript = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
            if not transcript:
                raise AppException(
                    message="No speech detected in the audio. Please speak clearly and try again.",
                    status_code=422,
                    error="Empty Transcription",
                )
            return {
                "transcript": transcript,
                "detected_language": info.language or (lang or "en"),
                "language_probability": round(float(info.language_probability or 0.0), 4),
                "duration_sec": round(float(info.duration or 0.0), 2),
            }
        except AppException:
            raise
        except Exception as exc:
            logger.exception("Whisper transcription failed: %s", exc)
            raise AppException(
                message=f"Audio transcription failed: {type(exc).__name__}",
                status_code=500,
                error="Transcription Error",
            )
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    logger.warning("Failed to remove temp audio file: %s", tmp_path)


whisper_service = WhisperService()
