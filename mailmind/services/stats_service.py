"""Aggregate email statistics and persist snapshots."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailmind.models.action_log import ActionLog
from mailmind.models.email import Email, EmailAIMetadata, EmailLabel
from mailmind.models.label import Label
from mailmind.models.stats import StatsSnapshot

SYSTEM_LABEL_KEYS = ("inbox", "archive", "trash", "review")


def compute_stats(db: Session, since: datetime | None) -> StatsSnapshot:
    """Compute dashboard aggregates for emails (optionally since ``received_at`` cutoff).

    Persists a row to ``stats_snapshots`` and returns it.
    """
    today_start = datetime.combine(date.today(), datetime.min.time())

    total_q = select(func.count()).select_from(Email)
    if since is not None:
        total_q = total_q.where(Email.received_at >= since)
    total = int(db.scalar(total_q) or 0)

    label_counts: dict[str, int] = {}
    for name in SYSTEM_LABEL_KEYS:
        label_id = db.scalar(select(Label.id).where(Label.name == name))
        if label_id is None:
            label_counts[name] = 0
            continue
        q = (
            select(func.count(func.distinct(Email.id)))
            .select_from(Email)
            .join(EmailLabel, EmailLabel.email_id == Email.id)
            .where(EmailLabel.label_id == label_id)
        )
        if since is not None:
            q = q.where(Email.received_at >= since)
        label_counts[name] = int(db.scalar(q) or 0)

    unclassified_q = (
        select(func.count())
        .select_from(Email)
        .outerjoin(EmailAIMetadata, EmailAIMetadata.email_id == Email.id)
        .where(EmailAIMetadata.id.is_(None))
    )
    if since is not None:
        unclassified_q = unclassified_q.where(Email.received_at >= since)
    unclassified = int(db.scalar(unclassified_q) or 0)

    processed_q = (
        select(func.count())
        .select_from(Email)
        .join(EmailAIMetadata, EmailAIMetadata.email_id == Email.id)
        .where(EmailAIMetadata.classified_at >= today_start)
    )
    if since is not None:
        processed_q = processed_q.where(Email.received_at >= since)
    processed_today = int(db.scalar(processed_q) or 0)

    sender_q = (
        select(Email.sender_email, func.count().label("cnt"))
        .group_by(Email.sender_email)
        .order_by(func.count().desc())
        .limit(10)
    )
    if since is not None:
        sender_q = sender_q.where(Email.received_at >= since)
    sender_rows = db.execute(sender_q).all()
    top_senders_payload: list[dict[str, Any]] = [
        {"email": row[0], "count": int(row[1])} for row in sender_rows
    ]

    cat_stmt = (
        select(EmailAIMetadata.category, func.count().label("cnt"))
        .join(Email, Email.id == EmailAIMetadata.email_id)
        .where(EmailAIMetadata.category.isnot(None))
        .where(EmailAIMetadata.category != "")
        .group_by(EmailAIMetadata.category)
        .order_by(func.count().desc())
    )
    if since is not None:
        cat_stmt = cat_stmt.where(Email.received_at >= since)
    cat_rows = db.execute(cat_stmt).all()
    top_categories_payload: list[dict[str, Any]] = [
        {"category": row[0], "count": int(row[1])} for row in cat_rows
    ]

    snapshot = StatsSnapshot(
        total_emails=total,
        inbox_count=label_counts["inbox"],
        archive_count=label_counts["archive"],
        trash_count=label_counts["trash"],
        review_count=label_counts["review"],
        unclassified=unclassified,
        processed_today=processed_today,
        top_senders=json.dumps(top_senders_payload),
        top_categories=json.dumps(top_categories_payload),
    )
    db.add(snapshot)
    db.flush()
    return snapshot


@dataclass(frozen=True)
class RecentActionRow:
    """One row for the stats \"Recent actions\" panel."""

    executed_at: datetime
    action_type: str
    status: str
    dry_run: bool
    batch_id: str | None
    subject: str | None
    error_msg: str | None


def fetch_recent_actions(db: Session, limit: int = 15) -> list[RecentActionRow]:
    """Latest action_log rows with optional email subject."""
    rows = db.execute(
        select(ActionLog, Email.subject)
        .outerjoin(Email, Email.id == ActionLog.email_id)
        .order_by(ActionLog.executed_at.desc())
        .limit(limit)
    ).all()
    out: list[RecentActionRow] = []
    for alog, subject in rows:
        out.append(
            RecentActionRow(
                executed_at=alog.executed_at,
                action_type=alog.action_type,
                status=alog.status,
                dry_run=bool(alog.dry_run),
                batch_id=alog.batch_id,
                subject=subject,
                error_msg=alog.error_msg,
            )
        )
    return out


def snapshot_payload(snapshot: StatsSnapshot) -> dict[str, Any]:
    """Structured dict for JSON export (includes parsed top lists)."""
    top_senders = json.loads(snapshot.top_senders) if snapshot.top_senders else []
    top_categories = json.loads(snapshot.top_categories) if snapshot.top_categories else []
    return {
        "id": snapshot.id,
        "snapshot_at": snapshot.snapshot_at.isoformat() if snapshot.snapshot_at else None,
        "total_emails": snapshot.total_emails,
        "inbox_count": snapshot.inbox_count,
        "archive_count": snapshot.archive_count,
        "trash_count": snapshot.trash_count,
        "review_count": snapshot.review_count,
        "unclassified": snapshot.unclassified,
        "processed_today": snapshot.processed_today,
        "top_senders": top_senders,
        "top_categories": top_categories,
    }
