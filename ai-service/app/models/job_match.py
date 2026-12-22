from datetime import datetime
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PK_TYPE


class AIJobMatch(Base):
    """Stores AI match scores, reasoning, and recruiter shortlisting status."""

    __tablename__ = "ai_job_matches"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uk_ai_match_user_job"),)

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    recruiter_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
