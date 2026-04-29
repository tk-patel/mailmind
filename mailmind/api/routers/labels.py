"""Label routes — CRUD + apply to emails."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import (
    LabelApplyRequest,
    LabelApplyResponse,
    LabelCreateRequest,
    LabelOut,
)
from mailmind.models.email import Email, EmailLabel
from mailmind.models.label import Label

router = APIRouter(prefix="/labels", tags=["Labels"])


@router.get("", response_model=list[LabelOut], summary="List all labels")
def list_labels(db: Session = Depends(get_db)) -> list[LabelOut]:
    """Return all labels (system and user-defined)."""
    labels = list(db.scalars(select(Label).order_by(Label.label_type, Label.name)))
    return [LabelOut.model_validate(lbl) for lbl in labels]


@router.post("", response_model=LabelOut, status_code=201, summary="Create label")
def create_label(body: LabelCreateRequest, db: Session = Depends(get_db)) -> LabelOut:
    """Create a new user-defined label."""
    existing = db.scalar(select(Label).where(Label.name == body.name))
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Label '{body.name}' already exists.")

    label = Label(
        name=body.name,
        label_type="user",
        color=body.color,
        description=body.description,
    )
    db.add(label)
    db.flush()
    return LabelOut.model_validate(label)


@router.delete("/{label_id}", status_code=204, summary="Delete label")
def delete_label(label_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a user-defined label. System labels cannot be deleted."""
    label = db.scalar(select(Label).where(Label.id == label_id))
    if label is None:
        raise HTTPException(status_code=404, detail="Label not found.")
    if label.label_type == "system":
        raise HTTPException(status_code=403, detail="System labels cannot be deleted.")
    db.delete(label)


@router.post("/{label_id}/apply", response_model=LabelApplyResponse, summary="Apply label to emails")
def apply_label(
    label_id: int,
    body: LabelApplyRequest,
    db: Session = Depends(get_db),
) -> LabelApplyResponse:
    """Apply an existing label to a list of email IDs."""
    label = db.scalar(select(Label).where(Label.id == label_id))
    if label is None:
        raise HTTPException(status_code=404, detail="Label not found.")

    applied = 0
    skipped = 0

    for email_id in body.email_ids:
        email = db.scalar(select(Email).where(Email.id == email_id))
        if email is None:
            skipped += 1
            continue

        existing = db.scalar(
            select(EmailLabel).where(
                EmailLabel.email_id == email_id,
                EmailLabel.label_id == label_id,
            )
        )
        if existing is not None:
            skipped += 1
            continue

        db.add(
            EmailLabel(
                email_id=email_id,
                label_id=label_id,
                applied_by=body.applied_by,
            )
        )
        applied += 1

    db.flush()

    return LabelApplyResponse(
        label_id=label_id,
        applied_count=applied,
        skipped_count=skipped,
    )
