"""Natural-language query commands.

Usage:
    mailmind ask "what are my most recent emails?"
    mailmind ask --session
"""

from __future__ import annotations

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt

app = typer.Typer(help="Ask questions about your email data.", invoke_without_command=True)
console = Console()




def _get_answer(
    question: str,
    session_id: str,
    provider_name: str | None,
    model: str | None,
    top_k: int,
) -> str:
    """Run the RAG pipeline and return the AI answer (no output side effects)."""
    from mailmind.core.config import get_settings
    from mailmind.core.database import get_session, init_db
    from mailmind.services.ai.agent import answer_question
    from mailmind.services.ai.provider import get_provider
    from mailmind.services.vector.store import VectorStore

    settings = get_settings()
    init_db()

    provider = get_provider(settings.ai, override_provider=provider_name, override_model=model)
    model_name = settings.ai.resolved_model(model)
    vector_store = VectorStore(settings.vector.path.expanduser())

    with get_session() as db:
        return answer_question(
            question=question,
            session_id=session_id,
            provider=provider,
            vector_store=vector_store,
            db=db,
            top_k=top_k,
            model_name=model_name,
        )


def _display_answer(answer: str) -> None:
    """Render the answer via Rich Markdown."""
    console.print()
    console.print(
        Panel(
            Markdown(answer),
            border_style="dim",
            padding=(1, 2),
        )
    )
    console.print()


@app.callback(invoke_without_command=True)
def ask(
    ctx: typer.Context,
    question: str | None = typer.Argument(None, help="Question to ask MailMind."),
    session: bool = typer.Option(
        False, "--session", "-s", help="Start an interactive multi-turn session."
    ),
    provider_name: str | None = typer.Option(
        None, "--provider", "-p", help="AI provider (ollama/openai/anthropic/lmstudio)."
    ),
    model: str | None = typer.Option(None, "--model", "-m", help="Model name override."),
    top_k: int = typer.Option(
        8, "--top-k", help="Number of emails to retrieve as context (default: 8)."
    ),
) -> None:
    """Ask a natural language question about your email data.

    Single-shot mode:
        mailmind ask "who emails me the most?"

    Interactive session mode:
        mailmind ask --session
    """
    if ctx.invoked_subcommand is not None:
        return

    if session:
        _run_session(provider_name, model, top_k)
        return

    if not question:
        console.print(ctx.get_help())
        return

    from mailmind.services.ai.agent import new_session_id

    session_id = new_session_id()
    with console.status("[dim]Searching emails and thinking...[/]", spinner="dots"):
        try:
            answer = _get_answer(question, session_id, provider_name, model, top_k)
        except ValueError as exc:
            console.print(f"[red]Error:[/] {exc}")
            raise typer.Exit(1) from exc
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]Unexpected error:[/] {exc}")
            raise typer.Exit(1) from exc

    _display_answer(answer)


def _run_session(
    provider_name: str | None,
    model: str | None,
    top_k: int,
) -> None:
    """Interactive multi-turn conversation loop."""
    from mailmind.services.ai.agent import new_session_id

    session_id = new_session_id()

    console.print(
        Panel.fit(
            "[bold cyan]MailMind Interactive Session[/]\n"
            "[dim]Type a question and press Enter. "
            "Type [bold]exit[/bold] or [bold]quit[/bold] to end.[/]",
            border_style="cyan",
        )
    )
    console.print(f"[dim]Session: {session_id}[/]")
    console.print()

    while True:
        try:
            question = Prompt.ask("[bold green]You[/]", console=console).strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Session ended.[/]")
            break

        if not question:
            continue

        if question.lower() in {"exit", "quit", "bye", ":q"}:
            console.print("[dim]Goodbye![/]")
            break

        with console.status("[dim]Searching emails and thinking...[/]", spinner="dots"):
            try:
                answer = _get_answer(question, session_id, provider_name, model, top_k)
            except Exception as exc:  # noqa: BLE001
                console.print(f"[red]Error:[/] {exc}")
                continue

        _display_answer(answer)
