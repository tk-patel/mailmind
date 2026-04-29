"""Runs persisted classification jobs (foreground CLI or subprocess worker).

Each job updates ``classification_jobs`` so dashboards and CLI status reflect progress.
"""

from __future__ import annotations

import subprocess
import sys
import traceback
from datetime import datetime

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mailmind.core.config import get_settings
from mailmind.core.database import SessionLocal, init_db
from mailmind.models.classification_job import ClassificationJob
from mailmind.models.email import Email
from mailmind.services.ai.classifier import (
    ClassifyResult,
    classify_email,
    get_all_emails,
    get_unclassified_emails,
)
from mailmind.services.ai.provider import get_provider
from mailmind.services.email_embedding_batch import embed_email_rows, fetch_pending_embedding_emails
from mailmind.services.label_engine import apply_rules
from mailmind.services.vector.store import VectorStore

JOB_PENDING = "pending"
JOB_RUNNING = "running"
JOB_COMPLETED = "completed"
JOB_FAILED = "failed"


def has_active_classification_job(session: Session) -> bool:
    """True when a job is queued or running (exclusive access matters for SQLite)."""
    n = session.scalar(
        select(func.count())
        .select_from(ClassificationJob)
        .where(ClassificationJob.status.in_((JOB_PENDING, JOB_RUNNING)))
    )
    return bool(n)


def _utc_naive_now() -> datetime:
    return datetime.utcnow()


def patch_classification_job(job_id: int, **fields: object) -> None:
    """Commit partial updates so other connections see progress."""
    with SessionLocal() as db:
        row = db.get(ClassificationJob, job_id)
        if row is None:
            return
        for key, val in fields.items():
            setattr(row, key, val)
        db.commit()


def create_classification_job(
    *,
    trigger_source: str,
    scan_all: bool,
    row_limit: int | None,
    email_id: int | None,
    dry_run: bool,
    reclassify: bool,
    classify_only: bool,
    provider: str | None,
    model: str | None,
) -> ClassificationJob:
    """Insert ``pending`` row and commit."""
    init_db()
    job = ClassificationJob(
        status=JOB_PENDING,
        trigger_source=trigger_source,
        scan_all=1 if scan_all else 0,
        row_limit=row_limit,
        email_id=email_id,
        dry_run=1 if dry_run else 0,
        reclassify=1 if reclassify else 0,
        classify_only=1 if classify_only else 0,
        provider_override=provider,
        model_override=model,
    )
    with SessionLocal() as db:
        db.add(job)
        db.commit()
        db.refresh(job)
        return job


def spawn_classification_worker(job_id: int) -> None:
    """Detached subprocess so the CLI returns immediately."""
    subprocess.Popen(
        [sys.executable, "-m", "mailmind.classification_job_worker", str(job_id)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        start_new_session=True,
    )


def _resolve_emails(session: Session, job: ClassificationJob) -> list[Email]:
    scan_all = job.scan_all == 1
    reclassify = job.reclassify == 1
    lim = job.row_limit

    if job.email_id is not None:
        row = session.get(Email, job.email_id)
        return [row] if row else []

    if reclassify:
        cap = None if scan_all else (lim if lim is not None else 10)
        return get_all_emails(session, limit=cap)

    cap = None if scan_all else (lim if lim is not None else 10)
    return get_unclassified_emails(session, limit=cap)


def _label_markup(label: str) -> str:
    colors = {"inbox": "cyan", "archive": "green", "trash": "red", "review": "yellow"}
    color = colors.get(label, "white")
    return f"[{color}]{label}[/{color}]"


def _results_table(results: list[ClassifyResult], dry_run: bool) -> Table:
    title = "Classification Results (DRY RUN)" if dry_run else "Classification Results"
    table = Table(title=title, show_lines=False)
    table.add_column("ID", style="dim", width=5)
    table.add_column("From", style="blue", max_width=28, no_wrap=True)
    table.add_column("Subject", max_width=36, no_wrap=True)
    table.add_column("Label", width=9)
    table.add_column("Category", width=14)
    table.add_column("Score", width=6)
    table.add_column("Summary", max_width=40)

    for r in results:
        summary = (r.summary[:37] + "…") if len(r.summary) > 40 else r.summary
        err_note = f"[red]{r.error[:36]}[/]" if r.error else summary
        table.add_row(
            str(r.email_id),
            r.sender_email,
            r.subject or "",
            _label_markup(r.importance_label),
            r.category,
            f"{r.importance_score:.2f}",
            err_note,
        )
    return table


def _bump_job_counters(job_id: int, *, succeeded_delta: int, failed_delta: int) -> None:
    with SessionLocal() as db:
        row = db.get(ClassificationJob, job_id)
        if row is None:
            return
        row.emails_processed = int(row.emails_processed or 0) + 1
        row.emails_succeeded = int(row.emails_succeeded or 0) + succeeded_delta
        row.emails_failed = int(row.emails_failed or 0) + failed_delta
        db.commit()


def execute_classification_job(job_id: int, *, interactive: bool = False) -> None:
    """Load job params and run classify → embed → rules with DB progress tracking."""
    init_db()
    console = Console()
    settings = get_settings()

    with SessionLocal() as db:
        job_row = db.get(ClassificationJob, job_id)
        if job_row is None:
            return
        if job_row.status in (JOB_COMPLETED, JOB_FAILED):
            return
        provider_override = job_row.provider_override
        model_override = job_row.model_override
        dry_run = job_row.dry_run == 1
        classify_only = job_row.classify_only == 1

    try:
        ai_provider = get_provider(
            settings.ai,
            override_provider=provider_override,
            override_model=model_override,
        )
    except ValueError as exc:
        patch_classification_job(
            job_id,
            status=JOB_FAILED,
            completed_at=_utc_naive_now(),
            error_message=str(exc),
        )
        return

    effective_model = settings.ai.resolved_model(model_override)

    patch_classification_job(
        job_id,
        status=JOB_RUNNING,
        started_at=_utc_naive_now(),
        error_message=None,
    )

    results: list[ClassifyResult] = []

    try:
        with SessionLocal() as db:
            job_ent = db.get(ClassificationJob, job_id)
            if job_ent is None:
                return
            emails = _resolve_emails(db, job_ent)

        patch_classification_job(job_id, emails_total=len(emails))

        if not emails:
            patch_classification_job(
                job_id,
                status=JOB_COMPLETED,
                completed_at=_utc_naive_now(),
            )
            if interactive:
                console.print("[yellow]No emails to classify.[/]")
            return

        if interactive:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("{task.completed}/{task.total}"),
                TimeElapsedColumn(),
                console=console,
                transient=True,
            ) as progress:
                task_ref = progress.add_task("Classifying…", total=len(emails))
                for email_row in emails:
                    with SessionLocal() as db:
                        em = db.get(Email, email_row.id)
                        if em is None:
                            continue
                        result = classify_email(
                            email=em,
                            provider=ai_provider,
                            db=db,
                            model_name=effective_model,
                            dry_run=dry_run,
                            vector_store=None,
                        )
                        db.commit()

                    results.append(result)

                    succeeded = 1 if not result.error else 0
                    failed = 1 if result.error else 0
                    _bump_job_counters(job_id, succeeded_delta=succeeded, failed_delta=failed)

                    subj = (email_row.subject or "")[:40]
                    progress.update(task_ref, description=f"[cyan]{subj}[/]")
                    progress.advance(task_ref)
        else:
            for email_row in emails:
                with SessionLocal() as db:
                    em = db.get(Email, email_row.id)
                    if em is None:
                        continue
                    result = classify_email(
                        email=em,
                        provider=ai_provider,
                        db=db,
                        model_name=effective_model,
                        dry_run=dry_run,
                        vector_store=None,
                    )
                    db.commit()

                results.append(result)

                succeeded = 1 if not result.error else 0
                failed = 1 if result.error else 0
                _bump_job_counters(job_id, succeeded_delta=succeeded, failed_delta=failed)

        if interactive:
            console.print(_results_table(results, dry_run))

        ok_ids = [r.email_id for r in results if not r.error]
        emb_created = 0
        emb_err = 0
        rule_hits = 0

        if not dry_run and not classify_only and ok_ids:
            vector_store = VectorStore(settings.vector.path)
            with SessionLocal() as db:
                pending_embed = fetch_pending_embedding_emails(
                    db,
                    only_email_ids=frozenset(ok_ids),
                    all_matching=True,
                )
                if pending_embed:
                    if interactive:
                        console.print("\n[bold cyan]Embedding vectors…[/]")
                    emb_prog_cm = Progress(
                        SpinnerColumn(),
                        TextColumn("[progress.description]{task.description}"),
                        BarColumn(),
                        TextColumn("{task.completed}/{task.total}"),
                        TimeElapsedColumn(),
                        console=console,
                        transient=not interactive,
                    )
                    with emb_prog_cm as emb_prog:
                        emb_task = emb_prog.add_task("Embedding…", total=len(pending_embed))

                        def _tick() -> None:
                            emb_prog.advance(emb_task)

                        emb_created, emb_err = embed_email_rows(
                            db,
                            ai_provider,
                            vector_store,
                            pending_embed,
                            progress_tick=_tick if interactive else None,
                            on_embed_error=(
                                (
                                    lambda em, exc: console.print(
                                        f"[red]Embed error email {em.id}: {exc}[/]"
                                    )
                                )
                                if interactive
                                else None
                            ),
                        )
                    db.commit()
                elif interactive:
                    console.print("\n[dim]Embedding skipped — none pending for this batch.[/]")

                if interactive:
                    console.print("\n[bold cyan]Applying rules…[/]")
                for rid in ok_ids:
                    em = db.get(Email, rid)
                    if em is None:
                        continue
                    match = apply_rules(em, db, dry_run=False)
                    if match:
                        rule_hits += 1
                db.commit()

            patch_classification_job(
                job_id,
                embeddings_created=emb_created,
                embedding_errors=emb_err,
                rule_matches=rule_hits,
            )

        patch_classification_job(
            job_id,
            status=JOB_COMPLETED,
            completed_at=_utc_naive_now(),
        )

        ok_n = sum(1 for r in results if not r.error)
        err_n = len(results) - ok_n
        if interactive:
            summary_parts = [f"[green]{ok_n} classified[/]"]
            if err_n:
                summary_parts.append(f"[red]{err_n} errors[/]")
            if dry_run:
                summary_parts.append("[dim](dry run)[/]")
            console.print("  ".join(summary_parts))

    except Exception as exc:  # noqa: BLE001
        tb = traceback.format_exc()
        patch_classification_job(
            job_id,
            status=JOB_FAILED,
            completed_at=_utc_naive_now(),
            error_message=f"{exc}\n{tb}",
        )
        if interactive:
            console.print(f"[red]Classification job failed:[/] {exc}")
