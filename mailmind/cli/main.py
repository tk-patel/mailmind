"""MailMind CLI entry point."""

from __future__ import annotations

import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel

from mailmind import __app_name__, __version__
from mailmind.cli.action import rules_app, run_app
from mailmind.cli.auth import app as auth_app
from mailmind.cli.fetch import app as fetch_app
from mailmind.cli.classification_jobs_cmd import app as classification_jobs_app
from mailmind.cli.label import app as classify_app, embed as embed_command
from mailmind.cli.query import app as ask_app
from mailmind.cli.stats import app as stats_app
from mailmind.cli.doctor import run_doctor
from mailmind.core.database import init_db

app = typer.Typer(
    name="mailmind",
    help="AI-powered email management CLI.",
    no_args_is_help=True,
    add_help_option=False,
    rich_markup_mode="rich",
)

console = Console()


def _print_welcome_panel() -> None:
    console.print(
        Panel.fit(
            f"[bold cyan]{__app_name__}[/] v{__version__}\n"
            "[dim]AI-powered email management and automation[/]",
            border_style="cyan",
        )
    )


def version_callback(value: bool) -> None:
    if value:
        console.print(f"{__app_name__} v{__version__}")
        raise typer.Exit()


def help_callback(ctx: typer.Context, value: bool) -> None:
    if value:
        _print_welcome_panel()
        console.print(ctx.get_help())
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit.",
    ),
    help_: bool = typer.Option(
        False,
        "--help",
        "-h",
        callback=help_callback,
        is_eager=True,
        help="Show this message and exit.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        help="Print SQL echo (stderr), Gmail/API hints, and approximate token counts.",
    ),
) -> None:
    del version, help_
    from mailmind.core.database import set_sql_echo
    from mailmind.core.verbose import set_verbose

    set_verbose(verbose)
    set_sql_echo(verbose)

    if ctx.invoked_subcommand is None and not ctx.resilient_parsing:
        _print_welcome_panel()


@app.command("doctor")
def doctor_cmd() -> None:
    """Check Gmail tokens, Ollama, SQLite migrations, and Chroma paths."""
    init_db()
    run_doctor()


@app.command("serve")
def serve(port: int = typer.Option(8000, "--port", "-p", help="Port to bind API server.")) -> None:
    """Run the FastAPI app via Uvicorn."""
    init_db()
    uvicorn.run("mailmind.api.app:app", host="127.0.0.1", port=port, reload=False)


app.add_typer(auth_app, name="auth")
app.add_typer(fetch_app, name="fetch")
app.add_typer(classify_app, name="classify")
app.add_typer(classification_jobs_app, name="classification-jobs")
app.command("embed")(embed_command)
app.add_typer(rules_app, name="rules")
app.add_typer(run_app, name="run")
app.add_typer(ask_app, name="ask")
app.add_typer(stats_app, name="stats")
