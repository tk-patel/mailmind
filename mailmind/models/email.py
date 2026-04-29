"""Email-related ORM models."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mailmind.models import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(
        Text, nullable=False, default="gmail", server_default=text("'gmail'")
    )
    email_address: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    display_name: Mapped[Optional[str]] = mapped_column(Text)
    token_path: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    emails: Mapped[list[Email]] = relationship(back_populates="account", cascade="all, delete-orphan")


class Email(Base):
    __tablename__ = "emails"
    __table_args__ = (
        UniqueConstraint("account_id", "provider_id", name="uq_emails_account_provider"),
        Index("idx_emails_sender", "sender_email"),
        Index("idx_emails_received", "received_at"),
        Index("idx_emails_thread", "thread_id"),
        Index("idx_emails_account", "account_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    provider_id: Mapped[str] = mapped_column(Text, nullable=False)
    thread_id: Mapped[Optional[str]] = mapped_column(Text)
    subject: Mapped[Optional[str]] = mapped_column(Text)
    sender_name: Mapped[Optional[str]] = mapped_column(Text)
    sender_email: Mapped[str] = mapped_column(Text, nullable=False)
    recipients: Mapped[Optional[str]] = mapped_column(Text)
    cc: Mapped[Optional[str]] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    body_text: Mapped[Optional[str]] = mapped_column(Text)
    body_html: Mapped[Optional[str]] = mapped_column(Text)
    snippet: Mapped[Optional[str]] = mapped_column(Text)
    has_attachments: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer)
    is_read: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    provider_labels: Mapped[Optional[str]] = mapped_column(Text)
    raw_headers: Mapped[Optional[str]] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    account: Mapped[Account] = relationship(back_populates="emails")
    ai_metadata: Mapped[Optional[EmailAIMetadata]] = relationship(
        back_populates="email", cascade="all, delete-orphan"
    )
    labels: Mapped[list[EmailLabel]] = relationship(back_populates="email", cascade="all, delete-orphan")
    action_logs: Mapped[list[ActionLog]] = relationship(back_populates="email")


class EmailAIMetadata(Base):
    __tablename__ = "email_ai_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_id: Mapped[int] = mapped_column(
        ForeignKey("emails.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    summary: Mapped[Optional[str]] = mapped_column(Text)
    importance_label: Mapped[Optional[str]] = mapped_column(Text)
    importance_score: Mapped[Optional[float]] = mapped_column(Float)
    category: Mapped[Optional[str]] = mapped_column(Text)
    action_suggestion: Mapped[Optional[str]] = mapped_column(Text)
    sentiment: Mapped[Optional[str]] = mapped_column(Text)
    topics: Mapped[Optional[str]] = mapped_column(Text)
    entities: Mapped[Optional[str]] = mapped_column(Text)
    embedding_id: Mapped[Optional[str]] = mapped_column(Text)
    model_used: Mapped[Optional[str]] = mapped_column(Text)
    classified_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    classification_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )

    email: Mapped[Email] = relationship(back_populates="ai_metadata")


class EmailLabel(Base):
    __tablename__ = "email_labels"

    email_id: Mapped[int] = mapped_column(
        ForeignKey("emails.id", ondelete="CASCADE"), primary_key=True
    )
    label_id: Mapped[int] = mapped_column(
        ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True
    )
    applied_by: Mapped[str] = mapped_column(
        Text, nullable=False, default="ai", server_default=text("'ai'")
    )
    applied_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    email: Mapped[Email] = relationship(back_populates="labels")
    label: Mapped[Label] = relationship(back_populates="emails")


class AIConversation(Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (Index("idx_ai_conv_session", "session_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[Optional[str]] = mapped_column(Text)
    token_count: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


from mailmind.models.action_log import ActionLog  # noqa: E402
from mailmind.models.label import Label  # noqa: E402
