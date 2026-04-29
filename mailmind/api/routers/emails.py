"""Email routes — list, detail, summary, classify."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from mailmind.api.deps import get_db, get_provider_dep, get_vector_store_dep
from mailmind.api.schemas import (
    ClassifyEmailRequest,
    ClassifyEmailResponse,
    EmailListResponse,
    EmailOut,
    EmailSummaryResponse,
)
from mailmind.models.email import Email, EmailAIMetadata, EmailLabel
from mailmind.models.label import Label
from mailmind.services.ai.classifier import classify_email
from mailmind.services.ai.provider import AIProvider
from mailmind.services.vector.store import VectorStore

router = APIRouter(prefix="/emails", tags=["Emails"])


def _email_to_out(email: Email) -> EmailOut:
    """Convert ORM Email to EmailOut, including labels with applied_by."""
    labels_out = []
    for el in email.labels:
        labels_out.append(
            {
                "id": el.label.id,
                "name": el.label.name,
                "label_type": el.label.label_type,
                "applied_by": el.applied_by,
            }
        )
    data = EmailOut.model_validate(email)
    data.labels = labels_out  # type: ignore[assignment]
    return data


@router.get("", response_model=EmailListResponse, summary="List emails")
def list_emails(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    label: Optional[str] = Query(None, description="Filter by label name"),
    sender: Optional[str] = Query(None, description="Filter by sender email (partial match)"),
    since: Optional[datetime] = Query(None, description="Only emails received after this ISO datetime"),
    until: Optional[datetime] = Query(None, description="Only emails received before this ISO datetime"),
    search: Optional[str] = Query(None, description="Substring search on subject or sender"),
    db: Session = Depends(get_db),
) -> EmailListResponse:
    """Return a paginated list of emails with optional filters."""
    stmt = (
        select(Email)
        .options(
            selectinload(Email.ai_metadata),
            selectinload(Email.labels).selectinload(EmailLabel.label),
        )
        .order_by(Email.received_at.desc())
    )

    if label:
        label_id = db.scalar(select(Label.id).where(Label.name == label))
        if label_id is None:
            return EmailListResponse(total=0, offset=offset, limit=limit, items=[])
        stmt = stmt.join(EmailLabel, EmailLabel.email_id == Email.id).where(
            EmailLabel.label_id == label_id
        )

    if sender:
        stmt = stmt.where(Email.sender_email.ilike(f"%{sender}%"))

    if since:
        stmt = stmt.where(Email.received_at >= since)

    if until:
        stmt = stmt.where(Email.received_at <= until)

    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            (Email.subject.ilike(pattern)) | (Email.sender_email.ilike(pattern))
        )

    total = db.scalar(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    ) or 0

    rows = list(db.scalars(stmt.offset(offset).limit(limit)).unique())

    items = []
    for email in rows:
        out = EmailOut.model_validate(email)
        labels_out = []
        for el in email.labels:
            labels_out.append(
                {
                    "id": el.label.id,
                    "name": el.label.name,
                    "label_type": el.label.label_type,
                    "applied_by": el.applied_by,
                }
            )
        out.labels = labels_out  # type: ignore[assignment]
        items.append(out)

    return EmailListResponse(total=total, offset=offset, limit=limit, items=items)


@router.get("/{email_id}", response_model=EmailOut, summary="Get email by ID")
def get_email(email_id: int, db: Session = Depends(get_db)) -> EmailOut:
    """Fetch a single email with its AI metadata and labels."""
    email = db.scalar(
        select(Email)
        .options(
            selectinload(Email.ai_metadata),
            selectinload(Email.labels).selectinload(EmailLabel.label),
        )
        .where(Email.id == email_id)
    )
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")

    out = EmailOut.model_validate(email)
    labels_out = []
    for el in email.labels:
        labels_out.append(
            {
                "id": el.label.id,
                "name": el.label.name,
                "label_type": el.label.label_type,
                "applied_by": el.applied_by,
            }
        )
    out.labels = labels_out  # type: ignore[assignment]
    return out


@router.get("/{email_id}/summary", response_model=EmailSummaryResponse, summary="Get email AI summary")
def get_email_summary(email_id: int, db: Session = Depends(get_db)) -> EmailSummaryResponse:
    """Return the AI-generated summary and action suggestion for an email."""
    email = db.scalar(select(Email).where(Email.id == email_id))
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")

    meta = db.scalar(
        select(EmailAIMetadata).where(EmailAIMetadata.email_id == email_id)
    )

    return EmailSummaryResponse(
        email_id=email_id,
        subject=email.subject,
        summary=meta.summary if meta else None,
        action_suggestion=meta.action_suggestion if meta else None,
    )


@router.post("/{email_id}/classify", response_model=ClassifyEmailResponse, summary="Classify email")
def classify_email_route(
    email_id: int,
    body: ClassifyEmailRequest,
    db: Session = Depends(get_db),
    default_provider: AIProvider = Depends(get_provider_dep),
    vector_store: VectorStore = Depends(get_vector_store_dep),
) -> ClassifyEmailResponse:
    """Trigger (re-)classification of a single email using the AI provider."""
    email = db.scalar(select(Email).where(Email.id == email_id))
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")

    from mailmind.core.config import get_settings
    from mailmind.services.ai.provider import get_provider

    settings = get_settings()
    if body.provider or body.model:
        from copy import deepcopy
        ai_settings = deepcopy(settings.ai)
        if body.provider:
            ai_settings.default_provider = body.provider
        if body.model:
            ai_settings.default_model = body.model
        provider = get_provider(ai_settings)
    else:
        provider = default_provider

    model_name = settings.ai.resolved_model(body.model)

    result = classify_email(
        email=email,
        provider=provider,
        db=db,
        model_name=model_name,
        dry_run=body.dry_run,
        vector_store=None if body.dry_run else vector_store,
    )

    return ClassifyEmailResponse(
        email_id=result.email_id,
        importance_label=result.importance_label,
        importance_score=result.importance_score,
        category=result.category,
        sentiment=result.sentiment,
        summary=result.summary,
        action_suggestion=result.action_suggestion,
        model_used=result.model_used,
        dry_run=result.dry_run,
    )


@router.get("/threads/{thread_id}", response_model=list[EmailOut], summary="Get thread emails")
def get_thread(thread_id: str, db: Session = Depends(get_db)) -> list[EmailOut]:
    """Return all emails belonging to the same Gmail thread."""
    emails = list(
        db.scalars(
            select(Email)
            .options(
                selectinload(Email.ai_metadata),
                selectinload(Email.labels).selectinload(EmailLabel.label),
            )
            .where(Email.thread_id == thread_id)
            .order_by(Email.received_at.asc())
        ).unique()
    )
    result = []
    for email in emails:
        out = EmailOut.model_validate(email)
        labels_out = []
        for el in email.labels:
            labels_out.append(
                {
                    "id": el.label.id,
                    "name": el.label.name,
                    "label_type": el.label.label_type,
                    "applied_by": el.applied_by,
                }
            )
        out.labels = labels_out  # type: ignore[assignment]
        result.append(out)
    return result
