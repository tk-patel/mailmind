"""Rule ORM model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from mailmind.models import Base


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default=text("50")
    )
    is_active: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    sender_contains: Mapped[Optional[str]] = mapped_column(Text)
    subject_contains: Mapped[Optional[str]] = mapped_column(Text)
    body_contains: Mapped[Optional[str]] = mapped_column(Text)
    sender_not_contains: Mapped[Optional[str]] = mapped_column(Text)
    older_than_days: Mapped[Optional[int]] = mapped_column(Integer)
    apply_label: Mapped[str] = mapped_column(Text, nullable=False)
    also_apply_label: Mapped[Optional[str]] = mapped_column(Text)
    stop_processing: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
