"""Integration-style pipeline test (fetch simulated → classify → rules)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from mailmind.models.email import Account, Email
from mailmind.models.rule import Rule
from mailmind.services.ai.classifier import classify_email
from mailmind.services.ai.provider import AIProvider, ClassificationResult
from mailmind.services.label_engine import apply_rules


class StubAI(AIProvider):
    def classify(self, text: str) -> ClassificationResult:
        return ClassificationResult(importance_label="inbox", summary="stubbed")

    def summarize(self, text: str) -> str:
        return ""

    def embed(self, text: str) -> list[float]:
        return [0.1, 0.2]

    def chat(self, messages: list[dict[str, str]]) -> str:
        return ""


def test_classify_then_rules_pipeline(db_session: Session) -> None:
    """Simulate a synced row, dry-run classify, then evaluate a matching rule."""
    account = Account(
        provider="gmail",
        email_address="pipeline@test.com",
        token_path="/tmp/pipeline",
        is_active=1,
    )
    db_session.add(account)
    db_session.flush()

    email = Email(
        account_id=account.id,
        provider_id="mid-pipe",
        sender_email="bob@widgets.com",
        subject="Important widgets",
        body_text="hello pipeline body",
        received_at=datetime.utcnow(),
    )
    db_session.add(email)
    db_session.flush()

    classify_email(email, StubAI(), db_session, model_name="stub", dry_run=True)

    db_session.add(
        Rule(name="widgets", priority=1, apply_label="review", subject_contains="widgets"),
    )
    db_session.commit()

    match = apply_rules(email, db_session, dry_run=True)
    assert match is not None
    assert match.apply_label == "review"
