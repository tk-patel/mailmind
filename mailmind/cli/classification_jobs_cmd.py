"""Inspect persisted classification batch jobs."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table
from sqlalchemy import desc, select

from mailmind.core.database import get_session, init_db
from mailmind.models.classification_job import ClassificationJob

app = typer.Typer(help="List and inspect AI classification batch jobs.")
console = Console()


@app.command("list")
def jobs_list(
    limit: int = typer.Option(20, "--limit", "-n", min=1, max=500, help="Max rows."),
) -> None:
    """Show recent classification jobs (newest first)."""
    init_db()
    with get_session() as db:
        rows = list(
            db.scalars(
                select(ClassificationJob).order_by(desc(ClassificationJob.created_at)).limit(limit)
            )
        )

    if not rows:
        console.print("[dim]No classification jobs yet.[/]")
        return

    tbl = Table(title="Classification jobs", highlight=True)
    tbl.add_column("ID", justify="right")
    tbl.add_column("Status")
    tbl.add_column("Src")
    tbl.add_column("Progress", width=14)
    tbl.add_column("Created")

    for j in rows:
        prog = f"{j.emails_processed}/{j.emails_total}"
        tbl.add_row(
            str(j.id),
            j.status,
            j.trigger_source,
            prog,
            str(j.created_at)[:19],
        )
    console.print(tbl)


@app.command("show")
def jobs_show(
    job_id: int = typer.Argument(..., help="Job ID from list."),
) -> None:
    """Print full detail for one classification job."""
    init_db()
    with get_session() as db:
        j = db.get(ClassificationJob, job_id)

    if j is None:
        console.print(f"[red]No job with id={job_id}.[/]")
        raise typer.Exit(code=1)

    console.print(f"[bold]Classification job[/] [cyan]{j.id}[/]")
    console.print(f"  [bold]status[/]           {j.status}")
    console.print(f"  [bold]trigger[/]          {j.trigger_source}")
    console.print(f"  [bold]created[/]          {j.created_at}")
    console.print(f"  [bold]started[/]          {j.started_at}")
    console.print(f"  [bold]completed[/]        {j.completed_at}")
    console.print(f"  [bold]scan_all[/]         {bool(j.scan_all)}")
    console.print(f"  [bold]row_limit[/]        {j.row_limit}")
    console.print(f"  [bold]email_id[/]         {j.email_id}")
    console.print(f"  [bold]dry_run[/]          {bool(j.dry_run)}")
    console.print(f"  [bold]reclassify[/]       {bool(j.reclassify)}")
    console.print(f"  [bold]classify_only[/]    {bool(j.classify_only)}")
    console.print(f"  [bold]provider[/]         {j.provider_override}")
    console.print(f"  [bold]model[/]            {j.model_override}")
    console.print(f"  [bold]emails_total[/]     {j.emails_total}")
    console.print(f"  [bold]emails_processed[/] {j.emails_processed}")
    console.print(f"  [bold]emails_succeeded[/] {j.emails_succeeded}")
    console.print(f"  [bold]emails_failed[/]    {j.emails_failed}")
    console.print(f"  [bold]embeddings_created[/] {j.embeddings_created}")
    console.print(f"  [bold]embedding_errors[/] {j.embedding_errors}")
    console.print(f"  [bold]rule_matches[/]    {j.rule_matches}")
    if j.error_message:
        console.print(f"  [bold red]error[/]")
        console.print(f"[dim]{j.error_message[:4000]}[/]")
