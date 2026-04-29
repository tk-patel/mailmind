"""Stats routes — summary, top senders, categories."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import (
    CategoriesResponse,
    CategoryStat,
    SendersResponse,
    SenderStat,
    StatsResponse,
)
from mailmind.models.email import Email, EmailAIMetadata
from mailmind.services.stats_service import compute_stats, snapshot_payload

router = APIRouter(prefix="/stats", tags=["Stats"])


def _parse_since(since: Optional[str]) -> Optional[datetime]:
    """Parse a ?since= query param (ISO datetime string)."""
    if not since:
        return None
    try:
        return datetime.fromisoformat(since)
    except ValueError:
        return None


@router.get("", response_model=StatsResponse, summary="Dashboard stats")
def get_stats(
    since: Optional[str] = Query(
        None,
        description="ISO datetime cutoff. Only emails received after this are counted.",
    ),
    db: Session = Depends(get_db),
) -> StatsResponse:
    """Compute and return email dashboard statistics. Persists a snapshot row."""
    since_dt = _parse_since(since)
    snapshot = compute_stats(db, since_dt)
    payload = snapshot_payload(snapshot)

    return StatsResponse(
        snapshot_at=snapshot.snapshot_at,
        total_emails=payload["total_emails"],
        inbox_count=payload["inbox_count"],
        archive_count=payload["archive_count"],
        trash_count=payload["trash_count"],
        review_count=payload["review_count"],
        unclassified=payload["unclassified"],
        processed_today=payload["processed_today"],
        top_senders=[SenderStat(**s) for s in payload["top_senders"]],
        top_categories=[CategoryStat(**c) for c in payload["top_categories"]],
    )


@router.get("/senders", response_model=SendersResponse, summary="Top senders")
def get_top_senders(
    limit: int = Query(10, ge=1, le=100),
    since: Optional[str] = Query(None, description="ISO datetime cutoff"),
    db: Session = Depends(get_db),
) -> SendersResponse:
    """Return the top senders by email count."""
    since_dt = _parse_since(since)

    stmt = (
        select(Email.sender_email, func.count().label("cnt"))
        .group_by(Email.sender_email)
        .order_by(func.count().desc())
        .limit(limit)
    )
    if since_dt:
        stmt = stmt.where(Email.received_at >= since_dt)

    rows = db.execute(stmt).all()
    return SendersResponse(
        since=since,
        senders=[SenderStat(email=row[0], count=int(row[1])) for row in rows],
    )


@router.get("/categories", response_model=CategoriesResponse, summary="Category breakdown")
def get_categories(
    since: Optional[str] = Query(None, description="ISO datetime cutoff"),
    db: Session = Depends(get_db),
) -> CategoriesResponse:
    """Return email count breakdown by AI-classified category."""
    since_dt = _parse_since(since)

    stmt = (
        select(EmailAIMetadata.category, func.count().label("cnt"))
        .join(Email, Email.id == EmailAIMetadata.email_id)
        .where(EmailAIMetadata.category.isnot(None))
        .where(EmailAIMetadata.category != "")
        .group_by(EmailAIMetadata.category)
        .order_by(func.count().desc())
    )
    if since_dt:
        stmt = stmt.where(Email.received_at >= since_dt)

    rows = db.execute(stmt).all()
    return CategoriesResponse(
        since=since,
        categories=[CategoryStat(category=row[0], count=int(row[1])) for row in rows],
    )
