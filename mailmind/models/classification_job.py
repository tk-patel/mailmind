"""Classification batch job tracking (CLI background runs + API dashboards)."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String, Text, func, text

from sqlalchemy.orm import Mapped, mapped_column

from mailmind.models import Base


class ClassificationJob(Base):
    """Tracks each classify pipeline run (AI classify → embed → rules)."""

    __tablename__ = "classification_jobs"
    __table_args__ = (
        Index("idx_classification_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="cli", server_default=text("'cli'")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Mirrors classify CLI / POST body
    scan_all: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    row_limit: Mapped[Optional[int]] = mapped_column(Integer)
    email_id: Mapped[Optional[int]] = mapped_column(Integer)
    dry_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    reclassify: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    classify_only: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    provider_override: Mapped[Optional[str]] = mapped_column(Text)
    model_override: Mapped[Optional[str]] = mapped_column(Text)

    emails_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    emails_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    emails_succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    emails_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    embeddings_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    embedding_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    rule_matches: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    error_message: Mapped[Optional[str]] = mapped_column(Text)
