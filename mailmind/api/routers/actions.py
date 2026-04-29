"""Actions routes — batch trash/archive + batch status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import (
    ActionLogOut,
    ActionRequest,
    ActionResponse,
    BatchStatusResponse,
)
from mailmind.models.action_log import ActionLog
from mailmind.models.email import Email, EmailLabel
from mailmind.models.label import Label
from mailmind.services.action_runner import run_action

router = APIRouter(prefix="/actions", tags=["Actions"])


def _run_batch(action: str, body: ActionRequest, db: Session) -> ActionResponse:
    """Shared logic for trash and archive batch endpoints."""
    label = body.label or action  # default label = action name

    if body.email_ids:
        # Pin specific email IDs to the requested label temporarily by checking their existence
        missing = []
        for eid in body.email_ids:
            if db.scalar(select(Email).where(Email.id == eid)) is None:
                missing.append(eid)
        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Email IDs not found: {missing}",
            )

        # Apply label to the listed email_ids so run_action picks them up
        label_obj = db.scalar(select(Label).where(Label.name == label))
        if label_obj is None:
            from mailmind.models.label import Label as LabelModel
            label_obj = LabelModel(name=label, label_type="user")
            db.add(label_obj)
            db.flush()

        for eid in body.email_ids:
            existing = db.scalar(
                select(EmailLabel).where(
                    EmailLabel.email_id == eid,
                    EmailLabel.label_id == label_obj.id,
                )
            )
            if existing is None:
                db.add(EmailLabel(email_id=eid, label_id=label_obj.id, applied_by="api"))
        db.flush()

    result = run_action(
        action=action,
        label=label,
        limit=body.limit,
        dry_run=body.dry_run,
        db=db,
    )

    return ActionResponse(
        batch_id=result.batch_id,
        action=action,
        succeeded=result.succeeded,
        failed=result.failed,
        skipped=result.skipped,
        dry_run=body.dry_run,
    )


@router.post("/trash", response_model=ActionResponse, summary="Batch trash emails")
def batch_trash(body: ActionRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Move emails to trash. Operates on emails with the specified label (default: 'trash').
    Pass ``dry_run: true`` to preview without touching Gmail.
    """
    return _run_batch("trash", body, db)


@router.post("/archive", response_model=ActionResponse, summary="Batch archive emails")
def batch_archive(body: ActionRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Archive emails by removing them from the inbox. Default label filter: 'archive'.
    Pass ``dry_run: true`` to preview without touching Gmail.
    """
    return _run_batch("archive", body, db)


@router.get("/batches", response_model=list[BatchStatusResponse], summary="List recent batches")
def list_batches(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[BatchStatusResponse]:
    """Return the most recent batch IDs with aggregate status counts."""
    # Get distinct recent batch IDs
    from sqlalchemy import func, distinct

    batch_ids_q = (
        select(ActionLog.batch_id)
        .where(ActionLog.batch_id.isnot(None))
        .group_by(ActionLog.batch_id)
        .order_by(func.max(ActionLog.executed_at).desc())
        .limit(limit)
    )
    batch_ids = list(db.scalars(batch_ids_q))

    results = []
    for batch_id in batch_ids:
        logs = list(
            db.scalars(select(ActionLog).where(ActionLog.batch_id == batch_id))
        )
        entries = []
        for log in logs:
            subject = None
            if log.email_id:
                email = db.scalar(select(Email).where(Email.id == log.email_id))
                subject = email.subject if email else None
            entries.append(
                ActionLogOut(
                    id=log.id,
                    email_id=log.email_id,
                    action_type=log.action_type,
                    source=log.source,
                    dry_run=bool(log.dry_run),
                    status=log.status,
                    error_msg=log.error_msg,
                    batch_id=log.batch_id,
                    executed_at=log.executed_at,
                    subject=subject,
                )
            )

        status_counts = {"succeeded": 0, "failed": 0, "skipped": 0, "pending": 0}
        for log in logs:
            if log.status in status_counts:
                status_counts[log.status] += 1

        results.append(
            BatchStatusResponse(
                batch_id=batch_id,
                total=len(logs),
                succeeded=status_counts["succeeded"],
                failed=status_counts["failed"],
                skipped=status_counts["skipped"],
                pending=status_counts["pending"],
                entries=entries,
            )
        )

    return results


@router.get("/batches/{batch_id}", response_model=BatchStatusResponse, summary="Get batch status")
def get_batch(batch_id: str, db: Session = Depends(get_db)) -> BatchStatusResponse:
    """Return detailed status for a specific batch job."""
    logs = list(
        db.scalars(
            select(ActionLog)
            .where(ActionLog.batch_id == batch_id)
            .order_by(ActionLog.id.asc())
        )
    )
    if not logs:
        raise HTTPException(status_code=404, detail="Batch not found.")

    entries = []
    status_counts = {"succeeded": 0, "failed": 0, "skipped": 0, "pending": 0}

    for log in logs:
        subject = None
        if log.email_id:
            email = db.scalar(select(Email).where(Email.id == log.email_id))
            subject = email.subject if email else None

        entries.append(
            ActionLogOut(
                id=log.id,
                email_id=log.email_id,
                action_type=log.action_type,
                source=log.source,
                dry_run=bool(log.dry_run),
                status=log.status,
                error_msg=log.error_msg,
                batch_id=log.batch_id,
                executed_at=log.executed_at,
                subject=subject,
            )
        )
        if log.status in status_counts:
            status_counts[log.status] += 1

    return BatchStatusResponse(
        batch_id=batch_id,
        total=len(logs),
        succeeded=status_counts["succeeded"],
        failed=status_counts["failed"],
        skipped=status_counts["skipped"],
        pending=status_counts["pending"],
        entries=entries,
    )
