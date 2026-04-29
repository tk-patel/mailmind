"""Tests for batch Gmail actions and audit logging."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.action_log import ActionLog
from mailmind.models.email import Account, Email, EmailLabel
from mailmind.models.label import Label
from mailmind.services.action_runner import run_action


def test_dry_run_skips_gmail_calls(db_session: Session) -> None:
    account = Account(
        provider="gmail",
        email_address="user@test.com",
        token_path="/tmp/t",
        is_active=1,
    )
    db_session.add(account)
    db_session.flush()

    trash_label = db_session.scalar(select(Label).where(Label.name == "trash"))
    assert trash_label is not None

    email = Email(
        account_id=account.id,
        provider_id="msg-123",
        sender_email="a@test.com",
        subject="del",
        received_at=datetime.utcnow(),
    )
    db_session.add(email)
    db_session.flush()

    db_session.add(
        EmailLabel(email_id=email.id, label_id=trash_label.id, applied_by="ai"),
    )
    db_session.commit()

    gmail = MagicMock()

    result = run_action(
        "trash",
        "trash",
        limit=5,
        dry_run=True,
        db=db_session,
        gmail_client=gmail,
    )

    gmail.trash_message.assert_not_called()
    assert result.skipped == 1
    assert result.succeeded == 0

    logs = db_session.scalars(select(ActionLog).where(ActionLog.batch_id == result.batch_id)).all()
    assert len(logs) == 1
    assert logs[0].status == "skipped"
    assert logs[0].dry_run == 1


def test_live_run_invokes_gmail(db_session: Session) -> None:
    account = Account(
        provider="gmail",
        email_address="user2@test.com",
        token_path="/tmp/t2",
        is_active=1,
    )
    db_session.add(account)
    db_session.flush()

    trash_label = db_session.scalar(select(Label).where(Label.name == "trash"))
    assert trash_label is not None

    email = Email(
        account_id=account.id,
        provider_id="msg-456",
        sender_email="b@test.com",
        subject="del2",
        received_at=datetime.utcnow(),
    )
    db_session.add(email)
    db_session.flush()

    db_session.add(
        EmailLabel(email_id=email.id, label_id=trash_label.id, applied_by="ai"),
    )
    db_session.commit()

    gmail = MagicMock()

    result = run_action(
        "trash",
        "trash",
        limit=5,
        dry_run=False,
        db=db_session,
        gmail_client=gmail,
    )

    gmail.trash_message.assert_called_once_with(email.provider_id)
    assert result.succeeded == 1
    assert result.failed == 0
