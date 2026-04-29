"""Email statistics dashboard."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import typer
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from mailmind.core.database import get_session, init_db

app = typer.Typer(help="View email processing statistics.", invoke_without_command=True)
console = Console()


def _parse_since(value: str | None) -> datetime | None:
    """Parse ``--since`` into a naive local datetime cutoff (emails with ``received_at >= cutoff``)."""
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    lowered = raw.lower()

    m = re.fullmatch(r"(\d+)\s*d", lowered)
    if m:
        days = int(m.group(1))
        return datetime.now().replace(microsecond=0) - timedelta(days=days)

    m = re.fullmatch(r"(\d+)\s*h", lowered)
    if m:
        hours = int(m.group(1))
        return datetime.now().replace(microsecond=0) - timedelta(hours=hours)

    m = re.fullmatch(r"(\d+)\s*w", lowered)
    if m:
        weeks = int(m.group(1))
        return datetime.now().replace(microsecond=0) - timedelta(weeks=weeks)

    try:
        d = datetime.strptime(raw, "%Y-%m-%d")
        return d.replace(microsecond=0)
    except ValueError:
        pass

    console.print(
        "[red]Invalid --since. Use e.g. [bold]7d[/], [bold]24h[/], [bold]2w[/], or [bold]YYYY-MM-DD[/].[/]"
    )
    raise typer.Exit(code=1)


@app.callback(invoke_without_command=True)
def stats_cmd(
    ctx: typer.Context,
    since: str | None = typer.Option(
        None,
        "--since",
        help='Only include emails received after this cutoff (e.g. "7d", "24h", "2026-01-01").',
    ),
    export_path: str | None = typer.Option(
        None,
        "--export",
        help="Write snapshot JSON to this path.",
    ),
) -> None:
    """Show aggregate stats: overview, top senders, categories, recent actions."""
    if ctx.invoked_subcommand:
        return

    cutoff = _parse_since(since)

    init_db()
    from mailmind.services.stats_service import (
        compute_stats,
        fetch_recent_actions,
        snapshot_payload,
    )

    with get_session() as db:
        snap = compute_stats(db, cutoff)
        recent = fetch_recent_actions(db, limit=15)

    if export_path:
        out: dict = {
            "since_received_at_cutoff": cutoff.isoformat() if cutoff else None,
            "snapshot": snapshot_payload(snap),
        }
        path = Path(export_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, indent=2), encoding="utf-8")
        console.print(f"[green]Wrote[/] {path}")

    window_hint = ""
    if cutoff:
        window_hint = f"[dim]Emails received since {cutoff.isoformat(sep=' ', timespec='seconds')}[/]\n"

    overview_lines = [
        window_hint.rstrip(),
        f"Total emails (in scope): [bold]{snap.total_emails}[/]",
        f"Inbox label: {snap.inbox_count} · Archive: {snap.archive_count} · "
        f"Trash: {snap.trash_count} · Review: {snap.review_count}",
        f"Unclassified (no AI metadata): [bold]{snap.unclassified}[/]",
        f"Classified today (in scope): [bold]{snap.processed_today}[/]",
        f"Snapshot id: {snap.id} · stored in stats_snapshots",
    ]
    console.print(
        Panel(
            "\n".join(line for line in overview_lines if line),
            title="Overview",
            border_style="cyan",
        )
    )

    senders_tbl = Table(show_edge=False)
    senders_tbl.add_column("Sender", style="dim")
    senders_tbl.add_column("Count", justify="right")
    senders_data = json.loads(snap.top_senders) if snap.top_senders else []
    if not senders_data:
        senders_tbl.add_row("—", "0")
    else:
        for row in senders_data:
            senders_tbl.add_row(row.get("email", ""), str(row.get("count", 0)))

    cats_tbl = Table(show_edge=False)
    cats_tbl.add_column("Category")
    cats_tbl.add_column("Count", justify="right")
    cats_data = json.loads(snap.top_categories) if snap.top_categories else []
    if not cats_data:
        cats_tbl.add_row("—", "0")
    else:
        for row in cats_data:
            cats_tbl.add_row(str(row.get("category", "")), str(row.get("count", 0)))

    actions_tbl = Table(show_edge=False)
    actions_tbl.add_column("When", style="dim", max_width=19)
    actions_tbl.add_column("Action", max_width=10)
    actions_tbl.add_column("Status", max_width=10)
    actions_tbl.add_column("Subject", overflow="ellipsis")
    if not recent:
        actions_tbl.add_row("—", "—", "—", "No actions logged yet.")
    else:
        for r in recent:
            when = r.executed_at.strftime("%Y-%m-%d %H:%M")
            dry = " (dry)" if r.dry_run else ""
            status = f"{r.status}{dry}"
            subj = r.subject or ""
            if len(subj) > 64:
                subj = subj[:61] + "..."
            actions_tbl.add_row(when, r.action_type, status, subj)

    console.print(
        Columns(
            [
                Panel(senders_tbl, title="Top senders", border_style="green"),
                Panel(cats_tbl, title="Categories", border_style="yellow"),
            ],
            equal=True,
            expand=True,
        )
    )
    console.print(Panel(actions_tbl, title="Recent actions", border_style="magenta"))