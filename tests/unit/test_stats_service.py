"""Tests for stats aggregation."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.email import Account, Email, EmailAIMetadata, EmailLabel
from mailmind.models.label import Label
from mailmind.services.stats_service import compute_stats


def test_compute_stats_totals_and_unclassified(db_session: Session) -> None:
    acc = Account(provider="gmail", email_address="stats@test.com", token_path="/tmp/stats", is_active=1)
    db_session.add(acc)
    db_session.flush()

    inbox_lbl = db_session.scalar(select(Label).where(Label.name == "inbox"))
    assert inbox_lbl is not None

    base_time = datetime.utcnow()

    classified = Email(
        account_id=acc.id,
        provider_id="p-classified",
        sender_email="sender@company.com",
        subject="report",
        received_at=base_time - timedelta(days=3),
    )
    bare = Email(
        account_id=acc.id,
        provider_id="p-bare",
        sender_email="other@company.com",
        subject="noop",
        received_at=base_time - timedelta(days=2),
    )
    db_session.add_all([classified, bare])
    db_session.flush()

    db_session.add(EmailLabel(email_id=classified.id, label_id=inbox_lbl.id, applied_by="ai"))
    db_session.add(
        EmailAIMetadata(
            email_id=classified.id,
            summary="sum",
            importance_label="inbox",
            importance_score=0.8,
            category="work",
            sentiment="neutral",
            topics="[]",
            entities='{"people":[],"companies":[],"dates":[]}',
            classified_at=base_time - timedelta(days=1),
        )
    )
    db_session.commit()

    snap = compute_stats(db_session, since=None)
    assert snap.total_emails == 2
    assert snap.unclassified == 1
    assert snap.inbox_count == 1
