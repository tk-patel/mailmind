"""Action audit log ORM model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mailmind.models import Base


class ActionLog(Base):
    __tablename__ = "action_log"
    __table_args__ = (
        Index("idx_action_log_batch", "batch_id"),
        Index("idx_action_log_email", "email_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_id: Mapped[Optional[int]] = mapped_column(ForeignKey("emails.id"))
    action_type: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        Text, nullable=False, default="cli", server_default=text("'cli'")
    )
    dry_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="pending", server_default=text("'pending'")
    )
    error_msg: Mapped[Optional[str]] = mapped_column(Text)
    batch_id: Mapped[Optional[str]] = mapped_column(Text)
    executed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    email: Mapped[Optional[Email]] = relationship(back_populates="action_logs")


from mailmind.models.email import Email  # noqa: E402
