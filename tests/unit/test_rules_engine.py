"""Tests for ``label_engine`` rule ordering and matching."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from mailmind.models.email import Account, Email
from mailmind.models.rule import Rule
from mailmind.services.ai.provider import AIProvider, ClassificationResult
from mailmind.services.label_engine import apply_rules, process_email


class StubAI(AIProvider):
    def classify(self, text: str) -> ClassificationResult:
        return ClassificationResult(summary="stub")

    def summarize(self, text: str) -> str:
        return ""

    def embed(self, text: str) -> list[float]:
        return [0.0]

    def chat(self, messages: list[dict[str, str]]) -> str:
        return ""


def _make_email(db_session: Session, **fields: object) -> Email:
    uid = uuid.uuid4().hex[:10]
    acc = Account(
        provider="gmail",
        email_address=f"m_{uid}@acct.local",
        token_path=f"/tmp/{uid}",
        is_active=1,
    )
    db_session.add(acc)
    db_session.flush()

    defaults: dict[str, object] = {
        "account_id": acc.id,
        "provider_id": f"prov-{uid}",
        "sender_email": "someone@test.com",
        "subject": "sub",
        "body_text": "hello world",
        "received_at": datetime.now(UTC).replace(tzinfo=None),
    }
    defaults.update(fields)
    email = Email(**defaults)  # type: ignore[arg-type]
    db_session.add(email)
    db_session.flush()
    return email


def test_rules_priority_lower_first(db_session: Session) -> None:
    db_session.add(Rule(name="later", priority=20, apply_label="archive", sender_contains="test.com"))
    db_session.add(Rule(name="first", priority=10, apply_label="inbox", sender_contains="test.com"))
    db_session.commit()

    email = _make_email(db_session)
    match = apply_rules(email, db_session, dry_run=False)
    assert match is not None
    assert match.rule_name == "first"
    assert match.apply_label == "inbox"


def test_conditions_are_anded(db_session: Session) -> None:
    db_session.add(
        Rule(
            name="combo",
            priority=5,
            apply_label="review",
            sender_contains="good.com",
            subject_contains="INV",
        )
    )
    db_session.commit()

    ok = _make_email(db_session, sender_email="x@good.com", subject="INV-001")
    bad = _make_email(db_session, sender_email="x@bad.com", subject="INV-001")

    assert apply_rules(ok, db_session, dry_run=True) is not None
    assert apply_rules(bad, db_session, dry_run=True) is None


def test_stop_processing_skips_ai_when_forced_pipeline(db_session: Session) -> None:
    db_session.add(
        Rule(
            name="stop",
            priority=1,
            apply_label="archive",
            sender_contains="corp.com",
            stop_processing=1,
        )
    )
    db_session.commit()

    email = _make_email(db_session, sender_email="hi@corp.com")
    stub = StubAI()
    _, classify_result, _ = process_email(
        email,
        stub,
        db_session,
        dry_run=True,
        skip_ai_if_rule_matched=False,
    )
    assert classify_result is None


def test_older_than_days_matches_old_mail(db_session: Session) -> None:
    db_session.add(
        Rule(
            name="old",
            priority=1,
            apply_label="archive",
            older_than_days=1,
            sender_contains="old.com",
        )
    )
    db_session.commit()

    ancient = _make_email(db_session, sender_email="x@old.com")
    ancient.received_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
    db_session.flush()

    assert apply_rules(ancient, db_session, dry_run=True) is not None
