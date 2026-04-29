"""Statistics snapshot ORM model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from mailmind.models import Base


class StatsSnapshot(Base):
    __tablename__ = "stats_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    total_emails: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    inbox_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    archive_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    trash_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    unclassified: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    processed_today: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    top_senders: Mapped[Optional[str]] = mapped_column(Text)
    top_categories: Mapped[Optional[str]] = mapped_column(Text)
