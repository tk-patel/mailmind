"""Rules and batch action CLI."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.live import Live
from rich.table import Table
from sqlalchemy import delete, select

from mailmind.core.config import get_settings
from mailmind.core.database import get_session, init_db
from mailmind.models.action_log import ActionLog
from mailmind.models.email import Email
from mailmind.models.label import Label
from mailmind.models.rule import Rule
from mailmind.services.action_runner import run_action
from mailmind.services.ai.provider import get_provider
from mailmind.services.label_engine import (
    apply_rules,
    get_emails_without_labels,
    process_email,
)
from mailmind.services.vector.store import VectorStore

rules_app = typer.Typer(help="Manage labeling rules.")
run_app = typer.Typer(help="Execute actions (archive/trash/etc).")
console = Console()


@rules_app.command("list")
def rules_list() -> None:
    """List configured rules (priority ascending — lower runs first)."""
    init_db()
    with get_session() as db:
        rows = list(db.scalars(select(Rule).order_by(Rule.priority.asc(), Rule.id.asc())))

    if not rows:
        console.print("[dim]No rules defined. Use[/] [cyan]mailmind rules add[/][dim].[dim]")
        return

    table = Table(title="Classification Rules", highlight=True)
    table.add_column("ID", justify="right", width=5)
    table.add_column("Pri", justify="right", width=4)
    table.add_column("Active", width=7)
    table.add_column("Name", width=22, no_wrap=True)
    table.add_column("Match hints", width=44, overflow="ellipsis")
    table.add_column("Apply", width=22, no_wrap=True)
    for r in rows:
        hints: list[str] = []
        if r.sender_contains:
            hints.append(f"S:{r.sender_contains[:24]}")
        if r.subject_contains:
            hints.append(f"Sub:{r.subject_contains[:24]}")
        if r.body_contains:
            hints.append(f"B:{r.body_contains[:22]}…")
        if r.sender_not_contains:
            hints.append(f"¬S:{r.sender_not_contains[:20]}…")
        if r.older_than_days is not None:
            hints.append(f">{r.older_than_days}d")
        hint_txt = "; ".join(hints) if hints else "—"
        act = "[green]yes[/]" if r.is_active else "[dim]no[/]"
        also = f" (+{r.also_apply_label})" if r.also_apply_label else ""
        apply_txt = f"{r.apply_label}{also}"
        table.add_row(
            str(r.id),
            str(r.priority),
            act,
            r.name,
            hint_txt,
            apply_txt,
        )
    console.print(table)


@rules_app.command("add")
def rules_add(
    name: str = typer.Option(..., "--name", "-n", help="Short name for this rule."),
    apply_label: str = typer.Option(..., "--label", "-l", help="Label name to apply when matched."),
    priority: int = typer.Option(50, "--priority", "-p", help="Lower number runs earlier (default 50)."),
    sender_contains: str | None = typer.Option(None, "--sender-contains", help="Sender must contain substring."),
    subject_contains: str | None = typer.Option(None, "--subject-contains", help="Subject must contain substring."),
    body_contains: str | None = typer.Option(None, "--body-contains", help="Plain body text must contain substring."),
    sender_not_contains: str | None = typer.Option(
        None, "--sender-not-contains", help="Sender must not contain substring."
    ),
    older_than_days: int | None = typer.Option(
        None,
        "--older-than-days",
        min=1,
        help="Only match emails received before this age (days ago).",
    ),
    also_label: str | None = typer.Option(
        None, "--also-label", help="Optional second label to attach when matched."
    ),
) -> None:
    """Add a labeling rule."""
    condition_count = sum(
        1
        for x in (
            sender_contains,
            subject_contains,
            body_contains,
            sender_not_contains,
            older_than_days,
        )
        if x is not None and x != ""
    )
    if condition_count == 0:
        console.print(
            "[red]At least one condition is required:[/] "
            "use sender-contains / subject-contains / body-contains / "
            "sender-not-contains / older-than-days."
        )
        raise typer.Exit(code=1)

    init_db()
    with get_session() as db:
        rule = Rule(
            name=name,
            priority=priority,
            sender_contains=sender_contains,
            subject_contains=subject_contains,
            body_contains=body_contains,
            sender_not_contains=sender_not_contains,
            older_than_days=older_than_days,
            apply_label=apply_label,
            also_apply_label=also_label,
        )
        db.add(rule)
        db.flush()
        new_id = rule.id
        console.print(
            f"[green]Added rule id={new_id}[/] [bold]{name}[/] → [cyan]{apply_label}[/] "
            f"[dim](priority={priority})[/]"
        )


@rules_app.command("delete")
def rules_delete(
    rule_id: int = typer.Option(..., "--id", help="Database id of rule to delete."),
) -> None:
    """Remove a rule by id."""
    init_db()
    with get_session() as db:
        rule = db.get(Rule, rule_id)
        if rule is None:
            console.print(f"[red]No rule with id={rule_id}.[/]")
            raise typer.Exit(code=1)
        nm = rule.name
        db.execute(delete(Rule).where(Rule.id == rule_id))
    console.print(f"[green]Deleted rule[/] {rule_id} [dim]({nm})[/]")


@rules_app.command("run")
def rules_run(
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview matches — no database writes."),
    limit: int | None = typer.Option(
        None,
        "--limit",
        "-n",
        min=1,
        help="Max emails to evaluate (omit for all eligible).",
    ),
    process_all: bool = typer.Option(
        False,
        "--all",
        help="Evaluate every stored email (not only emails with zero MailMind labels).",
    ),
    with_ai: bool = typer.Option(
        False,
        "--with-ai",
        help="Run layers 2+3 via process_email after rules (requires AI backend).",
    ),
    provider: str | None = typer.Option(
        None,
        "--provider",
        "-p",
        help="With --with-ai: AI provider.",
    ),
    model: str | None = typer.Option(
        None,
        "--model",
        "-m",
        help="With --with-ai: override model.",
    ),
) -> None:
    """Apply rules to MailMind-unlabeled emails; use --dry-run for a preview."""

    settings = get_settings()
    init_db()

    ai_prov = None
    vector_store: VectorStore | None = None
    if with_ai:
        try:
            ai_prov = get_provider(settings.ai, override_provider=provider, override_model=model)
        except ValueError as exc:
            console.print(f"[red]Provider error:[/] {exc}")
            raise typer.Exit(code=1) from exc
        if not dry_run:
            vector_store = VectorStore(settings.vector.path)

    effective_model = settings.ai.resolved_model(model)

    with get_session() as db:
        if process_all:
            q = select(Email).order_by(Email.received_at.desc())
            if limit is not None:
                q = q.limit(limit)
            targets = list(db.scalars(q))
        else:
            targets = get_emails_without_labels(db, limit=limit)

        if not targets:
            console.print(
                "[yellow]No matching emails.[/] "
                "Try [cyan]mailmind fetch[/], or preview with "
                "[cyan]mailmind rules run --dry-run --all[/]."
            )
            raise typer.Exit()

        title = "Rules run" + (" (DRY RUN)" if dry_run else "")
        preview = Table(title=title, show_lines=False)
        preview.add_column("ID", justify="right", width=6)
        preview.add_column("From", width=34)
        preview.add_column("Subject", overflow="ellipsis", width=56)
        preview.add_column("Rule?", width=6)
        preview.add_column("Matched rule", width=26)
        preview.add_column("Rule labels", width=26)
        if with_ai:
            preview.add_column("AI", width=11)
            preview.add_column("Heuristic", width=24)

        rule_hits = 0
        pipeline_runs = 0

        for em in targets:
            if not with_ai:
                rm = apply_rules(em, db, dry_run=dry_run)
                if rm:
                    rule_hits += 1
                preview.add_row(*_preview_row_cells(em, rm, "", "", False))
            else:
                assert ai_prov is not None
                pipeline_runs += 1
                rm, clf, heur = process_email(
                    em,
                    ai_prov,
                    db,
                    model_name=effective_model,
                    dry_run=dry_run,
                    vector_store=vector_store if not dry_run else None,
                    skip_ai_if_rule_matched=False,
                )
                if rm:
                    rule_hits += 1
                clf_txt = (clf.importance_label[:9] + "…") if clf and clf.importance_label else "—"
                heur_disp = ",".join(heur.labels_applied) if heur.labels_applied else "—"
                preview.add_row(*_preview_row_cells(em, rm, clf_txt, heur_disp, True))

        console.print(preview)

        parts = [f"[cyan]{len(targets)}[/] email(s)", f"[green]{rule_hits}[/] rule match(es)"]
        if with_ai:
            parts.append(f"[bold]{pipeline_runs}[/] full pipeline run(s)")
        if dry_run:
            parts.append("[dim](no writes)[/]")
        console.print(" · ".join(parts))


def _preview_row_cells(
    em: Email,
    rm,
    clf_txt: str,
    heur_disp: str,
    with_ai: bool,
) -> tuple[str, ...]:
    subj_disp = em.subject or "—"
    if len(subj_disp) > 56:
        subj_disp = subj_disp[:53] + "…"
    frm = em.sender_email
    if len(frm) > 34:
        frm = frm[:31] + "…"
    rn = rm.rule_name if rm else ""
    rl_t = ""
    if rm:
        rl_t = rm.apply_label + (f", {rm.also_apply_label}" if rm.also_apply_label else "")
    rn_disp = rn[:26] + ("…" if len(rn) > 26 else "") if rn else "[dim]—[/]"
    rl_disp = rl_t[:26] + ("…" if len(rl_t) > 26 else "") if rl_t else "[dim]—[/]"
    base = (
        str(em.id),
        frm,
        subj_disp,
        "[green]yes[/]" if rm else "[dim]no[/]",
        rn_disp,
        rl_disp,
    )
    if with_ai:
        return (*base, clf_txt[:11], heur_disp[:22])
    return base


def _run_limit_or_all(limit: int | None, process_all: bool, verb: str) -> int | None:
    if process_all:
        return None
    if limit is None:
        console.print(
            f"[red]Specify --limit N or --all[/] for [cyan]mailmind run {verb}[/]."
        )
        raise typer.Exit(code=1)
    return limit


def _make_run_table(
    title: str,
    rows: list[tuple[str, str, str]],
    footer: str,
) -> Table:
    tbl = Table(title=title, caption=footer)
    tbl.add_column("ID", justify="right", width=7)
    tbl.add_column("Subject", overflow="ellipsis", width=52)
    tbl.add_column("Status", width=14)
    for rid, subj, st in rows[-18:]:
        tbl.add_row(rid, subj, st)
    return tbl


def _execute_batch_run(action: str, verb: str, eff_limit: int | None, label: str, dry_run: bool) -> None:
    """Shared trash/archive runner with live table + summary."""
    init_db()
    rows_ui: list[tuple[str, str, str]] = []

    def decorate_status(em: Email, lg: ActionLog) -> tuple[str, str, str]:
        subj = em.subject or "—"
        if len(subj) > 52:
            subj = subj[:49] + "…"
        if lg.status == "failed":
            stat = "[red]failed[/]"
        elif lg.status == "skipped":
            stat = "[yellow]skipped[/]"
        elif lg.status == "success":
            stat = "[green]success[/]"
        else:
            stat = lg.status
        return (str(em.id), subj, stat)

    title_txt = f"run {verb}" + (" [yellow](dry-run)[/]" if dry_run else "")
    footer_txt = "[dim]Connecting…[/]"

    with get_session() as db:
        lid = db.scalar(select(Label.id).where(Label.name == label))
        if lid is None:
            console.print(f"[red]Unknown label[/] [cyan]{label}[/]")
            raise typer.Exit(code=1)

        with Live(
            _make_run_table(title_txt, rows_ui, footer_txt),
            console=console,
            refresh_per_second=12,
        ) as live:

            def step(em: Email, lg: ActionLog) -> None:
                rows_ui.append(decorate_status(em, lg))
                footer = f"[dim]{lg.status}[/] · email id={em.id}"
                live.update(_make_run_table(title_txt, rows_ui, footer))

            result = run_action(action, label, eff_limit, dry_run, db, on_step=step)

    console.print(f"[bold]batch_id[/] [cyan]{result.batch_id}[/]")
    if result.succeeded == 0 and result.failed == 0 and result.skipped == 0:
        console.print("[yellow]No emails matched this label — nothing logged.[/]")
        return

    console.print(
        f"Succeeded: [green]{result.succeeded}[/] · "
        f"Failed: [red]{result.failed}[/] · "
        f"Skipped: [yellow]{result.skipped}[/]"
    )


@run_app.command("trash")
def run_trash(
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max emails to process."),
    process_all: bool = typer.Option(False, "--all", "-a", help="Process every email with the label."),
    label: str = typer.Option(
        "trash",
        "--label",
        "-l",
        help="MailMind label selecting candidate messages (default: trash).",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Log only — no Gmail trash calls."),
) -> None:
    """Move labeled messages to Gmail trash."""
    eff_limit = _run_limit_or_all(limit, process_all, "trash")
    _execute_batch_run("trash", "trash", eff_limit, label, dry_run)


@run_app.command("archive")
def run_archive(
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max emails to process."),
    process_all: bool = typer.Option(False, "--all", "-a", help="Process every email with the label."),
    label: str = typer.Option(
        "archive",
        "--label",
        "-l",
        help="MailMind label selecting candidate messages (default: archive).",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Log only — no Gmail archive calls."),
) -> None:
    """Remove INBOX (archive) for labeled messages."""
    eff_limit = _run_limit_or_all(limit, process_all, "archive")
    _execute_batch_run("archive", "archive", eff_limit, label, dry_run)


@run_app.command("status")
def run_status(
    batch_id: str = typer.Option(..., "--batch-id", help="Batch UUID from a previous run."),
) -> None:
    """Show per-email status rows for an action batch."""
    init_db()
    with get_session() as db:
        stmt = (
            select(ActionLog, Email)
            .outerjoin(Email, Email.id == ActionLog.email_id)
            .where(ActionLog.batch_id == batch_id)
            .order_by(ActionLog.id.asc())
        )
        pairs = list(db.execute(stmt).all())

    if not pairs:
        console.print(f"[yellow]No action_log rows for batch_id=[/][cyan]{batch_id}[/]")
        raise typer.Exit(code=1)

    console.print(f"[bold]Action batch[/] [cyan]{batch_id}[/]")
    tbl = Table(show_lines=False)
    tbl.add_column("Log", justify="right", style="dim", no_wrap=True)
    tbl.add_column("Email", justify="right", no_wrap=True)
    tbl.add_column("Action", no_wrap=True)
    tbl.add_column("Dry", no_wrap=True)
    tbl.add_column("Status", no_wrap=True)
    tbl.add_column("Subject", overflow="ellipsis", max_width=56)

    for lg, em in pairs:
        dry = "yes" if lg.dry_run else "no"
        subj = (em.subject if em else None) or "—"
        err_note = ""
        if lg.error_msg:
            err_note = f" · {lg.error_msg[:120]}"
        subj_cell = subj if not err_note else f"{subj}{err_note}"
        tbl.add_row(
            str(lg.id),
            str(lg.email_id or "—"),
            lg.action_type,
            dry,
            lg.status,
            subj_cell,
        )

    console.print(tbl)

