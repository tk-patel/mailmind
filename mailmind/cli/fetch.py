"""Fetch command group."""

from __future__ import annotations

from datetime import date
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn
from sqlalchemy import select

from mailmind.core.database import get_session, init_db
from mailmind.models.email import Account
from mailmind.services.gmail.sync import sync_emails

app = typer.Typer(help="Fetch emails from connected providers.", invoke_without_command=True)
console = Console()


def _escape_gmail_term(term: str) -> str:
    """Wrap a search term in double quotes when it contains spaces or quotes."""
    t = term.strip()
    if not t:
        return t
    if any(c in t for c in ' \t"\'()'):
        inner = t.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{inner}"'
    return t


def _build_query(
    base_query: str,
    since: date | None,
    from_addr: str | None,
    unread_only: bool,
    keywords: list[str],
) -> str:
    """Compose a Gmail ``q`` string from CLI flags."""
    query_parts: list[str] = []
    if base_query and base_query.strip():
        query_parts.append(base_query.strip())
    if from_addr and from_addr.strip():
        addr = from_addr.strip()
        query_parts.append(f"from:{_escape_gmail_term(addr)}")
    if unread_only:
        query_parts.append("is:unread")
    for raw in keywords:
        k = raw.strip()
        if k:
            query_parts.append(_escape_gmail_term(k))
    if since:
        query_parts.append(f"after:{since.strftime('%Y/%m/%d')}")
    return " ".join(query_parts).strip()


@app.callback(invoke_without_command=True)
def fetch(
    ctx: typer.Context,
    limit: int | None = typer.Option(
        None,
        "--limit",
        "-n",
        min=1,
        help="Maximum number of emails to fetch. Omit to fetch every message that matches the query.",
    ),
    query: str = typer.Option("", "--query", help="Raw Gmail search query (combined with other filters)."),
    since: str | None = typer.Option(
        None,
        "--since",
        help="Only fetch emails since date (YYYY-MM-DD).",
    ),
    from_addr: str | None = typer.Option(
        None,
        "--from",
        "-f",
        help="Only fetch mail from this sender address (Gmail from: …).",
    ),
    unread_only: bool = typer.Option(
        False,
        "--unread",
        "-u",
        help="Only fetch unread messages (is:unread).",
    ),
    keywords: Annotated[
        list[str],
        typer.Option(
            "--keyword",
            "-k",
            help="Keyword or phrase to search (subject/body/snippet). Repeat for multiple AND terms.",
        ),
    ] = [],
    no_ai: bool = typer.Option(
        False,
        "--no-ai",
        help="Skip AI classification phase after fetch (reserved for Phase 3).",
    ),
) -> None:
    """Fetch emails from the active Gmail account."""
    del no_ai
    if ctx.invoked_subcommand:
        return
    parsed_since: date | None = None
    if since:
        try:
            parsed_since = date.fromisoformat(since)
        except ValueError as exc:
            console.print("[red]Invalid --since value. Use YYYY-MM-DD.[/]")
            raise typer.Exit(code=1) from exc

    init_db()
    with get_session() as session:
        account = session.scalar(
            select(Account)
            .where(Account.provider == "gmail", Account.is_active == 1)
            .order_by(Account.id)
        )
        if account is None:
            console.print("[yellow]No active Gmail account. Run `mailmind auth connect` first.[/]")
            raise typer.Exit(code=1)

        resolved_query = _build_query(
            query,
            parsed_since,
            from_addr=from_addr,
            unread_only=unread_only,
            keywords=keywords,
        )
        if not resolved_query and limit is None:
            console.print(
                "[yellow]No filters and no --limit: syncing [bold]every[/] message that matches "
                "an empty Gmail query (typically your whole mailbox). This can take a long time and "
                "many API calls — consider [cyan]--since[/], [cyan]--limit[/], [cyan]--unread[/], or "
                "[cyan]--from[/].[/]"
            )

        total = max(limit or 1, 1)
        with Progress(
            TextColumn("[bold blue]Syncing[/]"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task("fetch", total=total)

            def advance(current: int, actual_total: int) -> None:
                progress.update(task_id, total=max(actual_total, 1), completed=current)

            result = sync_emails(
                account=account,
                query=resolved_query,
                limit=limit,
                db_session=session,
                progress_callback=advance,
            )

            progress.update(task_id, completed=max(result.processed_count, 1))

    console.print(
        "[green]Fetch complete.[/] "
        "new="
        f"{result.new_count}, updated={result.updated_count}, processed={result.processed_count}"
    )
