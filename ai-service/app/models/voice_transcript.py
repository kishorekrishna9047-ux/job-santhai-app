from datetime import datetime
from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PK_TYPE


class VoiceTranscript(Base):
    """Stores Whisper speech-to-text transcriptions for English/Tamil audio."""

    __tablename__ = "voice_transcripts"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    detected_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    transcript_text: Mapped[str] = mapped_column(Text, nullable=False)
    audio_duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
