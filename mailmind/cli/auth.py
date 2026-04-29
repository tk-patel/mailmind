"""Authentication command group."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table
from sqlalchemy import select

from mailmind.core.database import get_session, init_db
from mailmind.core.exceptions import AuthError
from mailmind.models.email import Account
from mailmind.services.gmail.auth import connect_account, revoke_account

app = typer.Typer(
    help="Connect and manage email account authentication.",
    invoke_without_command=True,
    no_args_is_help=True,
)
console = Console()


@app.command("connect")
def connect() -> None:
    """Start Gmail OAuth flow and store encrypted token."""
    try:
        account = connect_account()
    except AuthError as exc:
        console.print(f"[red]Auth failed:[/] {exc}")
        raise typer.Exit(code=1) from exc

    console.print(
        f"[green]Connected:[/] {account.email_address} "
        f"(token: {account.token_path})"
    )


@app.command("status")
def status() -> None:
    """Show authentication status."""
    init_db()
    with get_session() as session:
        accounts = session.scalars(select(Account).order_by(Account.created_at.desc())).all()

    if not accounts:
        console.print("[yellow]No connected accounts yet. Run `mailmind auth connect`.[/]")
        return

    table = Table(title="Connected Accounts")
    table.add_column("Email", style="cyan")
    table.add_column("Provider")
    table.add_column("Active")
    table.add_column("Last Synced")
    table.add_column("Token Path", overflow="fold")

    for account in accounts:
        table.add_row(
            account.email_address,
            account.provider,
            "yes" if account.is_active else "no",
            account.last_synced_at.isoformat(sep=" ", timespec="seconds")
            if account.last_synced_at
            else "-",
            account.token_path,
        )

    console.print(table)


@app.command("revoke")
def revoke(
    email: str | None = typer.Argument(
        None,
        help="Email address to revoke. If omitted, uses the only connected account.",
    ),
) -> None:
    """Deactivate account and remove local token."""
    target_email = email
    if not target_email:
        init_db()
        with get_session() as session:
            accounts = session.scalars(
                select(Account).where(Account.is_active == 1).order_by(Account.created_at.desc())
            ).all()
        if len(accounts) == 1:
            target_email = accounts[0].email_address
        elif not accounts:
            console.print("[yellow]No active account to revoke.[/]")
            raise typer.Exit(code=1)
        else:
            console.print("[red]Multiple active accounts. Pass an email to revoke.[/]")
            raise typer.Exit(code=1)

    try:
        revoke_account(target_email)
    except AuthError as exc:
        console.print(f"[red]Revoke failed:[/] {exc}")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Revoked:[/] {target_email}")
