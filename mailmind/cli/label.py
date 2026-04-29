"""Classify command — AI-powered email labeling."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from mailmind.core.config import get_settings
from mailmind.core.database import get_session, init_db
from mailmind.models.email import Email
from mailmind.services.ai.provider import get_provider
from mailmind.services.classification_pipeline import (
    create_classification_job,
    execute_classification_job,
    spawn_classification_worker,
)
from mailmind.services.email_embedding_batch import embed_email_rows, fetch_pending_embedding_emails
from mailmind.services.vector.store import VectorStore

app = typer.Typer(help="Classify and label emails with AI.", invoke_without_command=True)
console = Console()


@app.callback(invoke_without_command=True)
def classify(
    ctx: typer.Context,
    limit: int = typer.Option(10, "--limit", "-n", min=1, help="Max emails to classify."),
    all_emails: bool = typer.Option(
        False,
        "--all",
        help=(
            "Process all eligible emails (all unclassified by default; "
            "with --reclassify, entire corpus)."
        ),
    ),
    email_id: int | None = typer.Option(
        None,
        "--email-id",
        help="Classify or reclassify a specific email by ID.",
    ),
    model: str | None = typer.Option(
        None,
        "--model",
        "-m",
        help="Override AI model (e.g. qwen/qwen3.5-9b).",
    ),
    provider: str | None = typer.Option(
        None,
        "--provider",
        "-p",
        help="Override AI provider: ollama, openai, anthropic, lmstudio.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Run classification but do not save results.",
    ),
    reclassify: bool = typer.Option(
        False,
        "--reclassify",
        help="Include emails that already have AI classification (re-run the model).",
    ),
    classify_only: bool = typer.Option(
        False,
        "--classify-only",
        help="Classification only — skip vector embeddings and rule application after classify.",
    ),
    foreground: bool = typer.Option(
        False,
        "--foreground",
        "-F",
        help="Run blocking in this terminal. Default runs as a background job.",
    ),
) -> None:
    """Classify emails missing AI labels (skips already-classified mail unless --reclassify)."""
    if ctx.invoked_subcommand:
        return

    settings = get_settings()
    init_db()

    try:
        get_provider(settings.ai, override_provider=provider, override_model=model)
    except ValueError as exc:
        console.print(f"[red]Provider error:[/] {exc}")
        raise typer.Exit(code=1) from exc

    effective_model = settings.ai.resolved_model(model)
    provider_name = provider or settings.ai.default_provider
    pipeline_note = (
        "[dim](embed + rules after classify)[/]"
        if not classify_only
        else "[dim](classify only)[/]"
    )
    mode_note = "[bold](foreground)[/]" if foreground else "[bold](background job)[/]"
    console.print(
        f"[bold]Provider:[/] {provider_name}  "
        f"[bold]Model:[/] {effective_model}  "
        f"[bold]Dry-run:[/] {'yes' if dry_run else 'no'}  "
        f"{pipeline_note}  {mode_note}"
    )

    if email_id is not None:
        with get_session() as db:
            if db.get(Email, email_id) is None:
                console.print(f"[red]Email ID {email_id} not found.[/]")
                raise typer.Exit(code=1)

    row_limit = None if all_emails else limit

    job = create_classification_job(
        trigger_source="cli",
        scan_all=all_emails,
        row_limit=row_limit,
        email_id=email_id,
        dry_run=dry_run,
        reclassify=reclassify,
        classify_only=classify_only,
        provider=provider,
        model=model,
    )

    if foreground:
        execute_classification_job(job.id, interactive=True)
        console.print(f"\n[dim]Job record:[/] [cyan]mailmind classification-jobs show {job.id}[/]")
        return

    spawn_classification_worker(job.id)
    console.print(
        f"[green]Started classification job[/] [bold cyan]{job.id}[/] [dim](running in background)[/]"
    )
    console.print(
        f"  Status: [cyan]mailmind classification-jobs show {job.id}[/]\n"
        f"  Recent: [cyan]mailmind classification-jobs list[/]"
    )


@app.command()
def embed(
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max emails to embed."),
    all_emails: bool = typer.Option(
        False,
        "--all",
        help="Embed classified emails without embeddings (--all ignores --limit).",
    ),
    provider: str | None = typer.Option(
        None,
        "--provider",
        "-p",
        help="Override AI provider for embeddings: ollama, openai, lmstudio.",
    ),
) -> None:
    """Generate and store vector embeddings for classified emails.

    This command processes emails that have been classified but don't have embeddings yet.
    Embeddings enable semantic search in Phase 7.
    """
    settings = get_settings()
    init_db()

    try:
        ai_provider = get_provider(settings.ai, override_provider=provider)
    except ValueError as exc:
        console.print(f"[red]Provider error:[/] {exc}")
        raise typer.Exit(code=1) from exc

    provider_name = provider or settings.ai.default_provider
    console.print(
        f"[bold]Provider:[/] {provider_name}  "
        f"[bold]Vector Store:[/] {settings.vector.path}"
    )

    vector_store = VectorStore(settings.vector.path)

    with get_session() as db:
        emails = fetch_pending_embedding_emails(
            db,
            limit=limit,
            all_matching=all_emails,
        )

        if not emails:
            console.print(
                "[yellow]No emails need embedding. "
                "All classified emails already have embeddings.[/]"
            )
            raise typer.Exit()

        console.print(f"[cyan]Found {len(emails)} emails to embed.[/]")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
            transient=False,
        ) as progress:
            task = progress.add_task("Embedding…", total=len(emails))

            def _on_embed_error(em: Email, exc: Exception) -> None:
                console.print(f"[red]Error embedding email {em.id}: {exc}[/]")

            embedded_count, error_count = embed_email_rows(
                db,
                ai_provider,
                vector_store,
                emails,
                progress_tick=lambda: progress.advance(task),
                on_embed_error=_on_embed_error,
            )

        console.print(f"\n[bold green]✓ Successfully embedded {embedded_count} emails[/]")
        if error_count:
            console.print(f"[bold red]✗ {error_count} errors[/]")
        console.print(f"[dim]Total embeddings in store: {vector_store.count()}[/]")
