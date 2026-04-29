"""Classification batch job CRUD — mirrors ``mailmind classify`` enqueue + status polling."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import (
    ClassificationJobCreate,
    ClassificationJobListResponse,
    ClassificationJobOut,
)
from mailmind.models.classification_job import ClassificationJob
from mailmind.services.classification_pipeline import (
    create_classification_job,
    spawn_classification_worker,
)

router = APIRouter(prefix="/classification-jobs", tags=["Classification jobs"])


def _job_to_out(job: ClassificationJob) -> ClassificationJobOut:
    return ClassificationJobOut(
        id=job.id,
        status=job.status,
        trigger_source=job.trigger_source,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        scan_all=bool(job.scan_all),
        row_limit=job.row_limit,
        email_id=job.email_id,
        dry_run=bool(job.dry_run),
        reclassify=bool(job.reclassify),
        classify_only=bool(job.classify_only),
        provider_override=job.provider_override,
        model_override=job.model_override,
        emails_total=int(job.emails_total or 0),
        emails_processed=int(job.emails_processed or 0),
        emails_succeeded=int(job.emails_succeeded or 0),
        emails_failed=int(job.emails_failed or 0),
        embeddings_created=int(job.embeddings_created or 0),
        embedding_errors=int(job.embedding_errors or 0),
        rule_matches=int(job.rule_matches or 0),
        error_message=job.error_message,
    )


@router.post(
    "",
    response_model=ClassificationJobOut,
    status_code=201,
    summary="Enqueue classification pipeline",
)
def enqueue_classification_job(body: ClassificationJobCreate) -> ClassificationJobOut:
    """Create a tracked job and start the worker subprocess (same pipeline as CLI classify)."""
    row_limit = None if body.scan_all else (body.row_limit if body.row_limit is not None else 10)

    job = create_classification_job(
        trigger_source="api",
        scan_all=body.scan_all,
        row_limit=row_limit,
        email_id=body.email_id,
        dry_run=body.dry_run,
        reclassify=body.reclassify,
        classify_only=body.classify_only,
        provider=body.provider,
        model=body.model,
    )
    spawn_classification_worker(job.id)
    return _job_to_out(job)


@router.get(
    "",
    response_model=ClassificationJobListResponse,
    summary="List classification jobs",
)
def list_classification_jobs(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> ClassificationJobListResponse:
    """Historical batch runs, newest first."""
    total = db.scalar(select(func.count()).select_from(ClassificationJob)) or 0
    stmt = (
        select(ClassificationJob)
        .order_by(ClassificationJob.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list(db.scalars(stmt))
    return ClassificationJobListResponse(
        total=int(total),
        offset=offset,
        limit=limit,
        items=[_job_to_out(j) for j in rows],
    )


@router.get(
    "/{job_id}",
    response_model=ClassificationJobOut,
    summary="Get classification job status",
)
def get_classification_job(job_id: int, db: Session = Depends(get_db)) -> ClassificationJobOut:
    """Poll progress while ``status`` is ``pending`` or ``running``."""
    job = db.get(ClassificationJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Classification job not found")
    return _job_to_out(job)
