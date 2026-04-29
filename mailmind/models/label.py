"""Label ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mailmind.models import Base


class Label(Base):
    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    label_type: Mapped[str] = mapped_column(
        Text, nullable=False, default="system", server_default=text("'system'")
    )
    color: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    emails: Mapped[list[EmailLabel]] = relationship(back_populates="label", cascade="all, delete-orphan")


from mailmind.models.email import EmailLabel  # noqa: E402
