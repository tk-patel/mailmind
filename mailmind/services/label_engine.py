"""Rule-based labeling, AI classification, and lightweight heuristics."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.email import Email, EmailLabel
from mailmind.models.label import Label
from mailmind.models.rule import Rule
from mailmind.services.ai.classifier import ClassifyResult, classify_email
from mailmind.services.ai.provider import AIProvider
from mailmind.services.vector.store import VectorStore
from mailmind.utils.html_parser import clean_email_body


@dataclass
class RuleMatch:
    """Result of the first matching rule (priority order)."""

    rule_id: int
    rule_name: str
    apply_label: str
    also_apply_label: str | None
    stop_processing: bool


@dataclass
class HeuristicResult:
    """Labels suggested or applied by deterministic heuristics."""

    labels_applied: list[str]
    reasons: list[str]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _email_body_text(email: Email) -> str:
    return clean_email_body(email.body_text, email.body_html) or ""


def _rule_has_conditions(rule: Rule) -> bool:
    """Reject rules that would otherwise match every message."""
    return any(
        [
            rule.sender_contains,
            rule.subject_contains,
            rule.body_contains,
            rule.sender_not_contains,
            rule.older_than_days is not None,
        ]
    )


def _rule_conditions_met(rule: Rule, email: Email, body: str, now: datetime) -> bool:
    """All non-empty rule fields must pass (AND)."""
    if rule.sender_contains:
        if rule.sender_contains.lower() not in email.sender_email.lower():
            return False
    if rule.sender_not_contains:
        if rule.sender_not_contains.lower() in email.sender_email.lower():
            return False
    if rule.subject_contains:
        subj = (email.subject or "").lower()
        if rule.subject_contains.lower() not in subj:
            return False
    if rule.body_contains:
        if rule.body_contains.lower() not in body.lower():
            return False
    if rule.older_than_days is not None:
        received = email.received_at
        if received.tzinfo is None:
            received = received.replace(tzinfo=timezone.utc)
        cutoff = now - timedelta(days=rule.older_than_days)
        if received > cutoff:
            return False
    return True


def _get_or_create_label(name: str, db: Session) -> Label:
    label = db.scalar(select(Label).where(Label.name == name))
    if label is None:
        label = Label(name=name, label_type="user")
        db.add(label)
        db.flush()
    return label


def _attach_label(email: Email, label_name: str, db: Session, applied_by: str) -> None:
    label = _get_or_create_label(label_name, db)
    existing = db.scalar(
        select(EmailLabel).where(
            EmailLabel.email_id == email.id,
            EmailLabel.label_id == label.id,
        )
    )
    if existing is None:
        db.add(
            EmailLabel(
                email_id=email.id,
                label_id=label.id,
                applied_by=applied_by,
            )
        )


def apply_rules(email: Email, db: Session, dry_run: bool = False) -> RuleMatch | None:
    """Evaluate rules in priority order (lower ``priority`` first). Return first match."""
    stmt = (
        select(Rule)
        .where(Rule.is_active == 1)
        .order_by(Rule.priority.asc(), Rule.id.asc())
    )
    rules = list(db.scalars(stmt))
    if not rules:
        return None

    body = _email_body_text(email)
    now = _utc_now()

    for rule in rules:
        if not _rule_has_conditions(rule):
            continue
        if not _rule_conditions_met(rule, email, body, now):
            continue

        match = RuleMatch(
            rule_id=rule.id,
            rule_name=rule.name,
            apply_label=rule.apply_label,
            also_apply_label=rule.also_apply_label,
            stop_processing=bool(rule.stop_processing),
        )

        if not dry_run:
            _attach_label(email, rule.apply_label, db, "rule")
            if rule.also_apply_label:
                _attach_label(email, rule.also_apply_label, db, "rule")
            db.flush()
        return match

    return None


# Known bulk / marketing patterns (lightweight; AI handles nuance)
_NEWSLETTER_SENDER_PATTERNS = re.compile(
    r"(newsletter|digest|updates?@|mailer-daemon|notification@|bounce|mailing|substack|beehiiv)",
    re.I,
)
_INVOICE_SUBJECT = re.compile(
    r"\b(invoice|receipt|payment\s+received|payment\s+confirmation|order\s+confirm|your\s+receipt)\b",
    re.I,
)
_UNSUBSCRIBE_HINTS = re.compile(
    r"(list-unsubscribe|to\s+unsubscribe|unsubscribe\s+here|opt\s*out|email\s+preferences)",
    re.I,
)


def _existing_label_names(email_id: int, db: Session) -> set[str]:
    rows = db.scalars(
        select(Label.name)
        .join(EmailLabel, EmailLabel.label_id == Label.id)
        .where(EmailLabel.email_id == email_id)
    ).all()
    return set(rows)


def apply_heuristics(email: Email, db: Session, dry_run: bool = False) -> HeuristicResult:
    """Layer 3: deterministic signals — add labels with ``applied_by='heuristic'``."""
    existing = _existing_label_names(email.id, db)
    body = _email_body_text(email)
    subject = email.subject or ""
    headers = (email.raw_headers or "").lower()
    combined = f"{subject}\n{body}\n{headers}"
    reasons: list[str] = []
    to_apply: list[str] = []

    archive_candidate = False
    if _UNSUBSCRIBE_HINTS.search(combined) or "list-unsubscribe" in headers:
        archive_candidate = True
        reasons.append("unsubscribe / opt-out signals")

    if _NEWSLETTER_SENDER_PATTERNS.search(email.sender_email):
        archive_candidate = True
        reasons.append("newsletter-like sender")

    if archive_candidate and "inbox" not in existing and "review" not in existing:
        to_apply.append("archive")

    if _INVOICE_SUBJECT.search(subject) and "review" not in existing:
        to_apply.append("review")
        reasons.append("invoice / receipt style subject")

    # De-duplicate while preserving order
    seen: set[str] = set()
    unique_apply: list[str] = []
    for lbl in to_apply:
        if lbl not in seen:
            seen.add(lbl)
            unique_apply.append(lbl)

    if not dry_run:
        for lbl in unique_apply:
            _attach_label(email, lbl, db, "heuristic")
        db.flush()

    return HeuristicResult(labels_applied=list(unique_apply), reasons=reasons)


def process_email(
    email: Email,
    provider: AIProvider,
    db: Session,
    *,
    model_name: str = "",
    dry_run: bool = False,
    vector_store: VectorStore | None = None,
    skip_ai_if_rule_matched: bool = True,
) -> tuple[RuleMatch | None, ClassifyResult | None, HeuristicResult]:
    """Rules first; AI unless suppressed by ``skip_ai_if_rule_matched`` or ``stop_processing``.

    Layer order: rules → AI (optional) → heuristics.
    """
    rule_match = apply_rules(email, db, dry_run=dry_run)

    classify_result: ClassifyResult | None = None
    run_ai = rule_match is None or (
        not skip_ai_if_rule_matched and not rule_match.stop_processing
    )
    if run_ai:
        classify_result = classify_email(
            email,
            provider,
            db,
            model_name=model_name,
            dry_run=dry_run,
            vector_store=vector_store,
        )

    heur = apply_heuristics(email, db, dry_run=dry_run)
    return rule_match, classify_result, heur


def get_emails_without_labels(db: Session, limit: int | None = None) -> list[Email]:
    """Emails that have no rows in ``email_labels`` (candidates for rules)."""
    labeled = select(EmailLabel.email_id).distinct()
    stmt = select(Email).where(~Email.id.in_(labeled)).order_by(Email.received_at.desc())
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt))
