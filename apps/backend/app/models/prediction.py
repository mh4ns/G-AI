from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base

_JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class PredictionJob(Base):
    """Durable Digital Twin image-generation job scoped to a signed-in user (ADR-0002)."""

    __tablename__ = "prediction_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed')",
            name="ck_prediction_jobs_status",
        ),
        CheckConstraint(
            "detected_gender IN ('male', 'female', 'uncertain')",
            name="ck_prediction_jobs_detected_gender",
        ),
        CheckConstraint(
            "progress_current >= 0 AND progress_total >= 1 AND progress_percent >= 0 AND progress_percent <= 100",
            name="ck_prediction_jobs_progress_bounds",
        ),
        Index("ix_prediction_jobs_user_created", "user_id", "created_at"),
        Index("ix_prediction_jobs_user_cache", "user_id", "cache_key"),
    )

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued", nullable=False)
    detected_gender: Mapped[str] = mapped_column(
        String(20), default="uncertain", server_default="uncertain", nullable=False
    )
    gender_mismatch_warning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    progress_current: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    progress_total: Mapped[int] = mapped_column(Integer, default=3, server_default="3", nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    stage_message: Mapped[str] = mapped_column(String(255), default="", server_default="", nullable=False)
    completed_days: Mapped[list[int]] = mapped_column(_JSON_TYPE, default=list, nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_is_safety_filter: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    cached: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
