"""Health diagnostics for MailMind (credentials, DB, Ollama, Chroma)."""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import typer
from googleapiclient.discovery import build
from rich.console import Console
from rich.table import Table
from sqlalchemy import create_engine, select, text

from mailmind.core.config import get_settings
from mailmind.core.database import get_database_url, get_session, init_db
from mailmind.models.email import Account
from mailmind.services.gmail.auth import get_credentials

console = Console()


def _project_root_with_alembic() -> Path | None:
    """Best-effort locate repo root containing ``alembic.ini``."""
    start = Path(__file__).resolve().parent
    for base in [start, *start.parents]:
        if (base / "alembic.ini").exists():
            return base
    cwd = Path.cwd()
    if (cwd / "alembic.ini").exists():
        return cwd
    return None


def _check_database_file() -> tuple[bool, str]:
    settings = get_settings()
    db_path = settings.database.path.expanduser()
    parent = db_path.parent
    if not parent.exists():
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"cannot create DB dir: {exc}"
    if db_path.exists() and not os.access(db_path, os.R_OK):
        return False, f"SQLite file not readable: {db_path}"
    return True, str(db_path)


def _check_migrations_at_head() -> tuple[bool, str]:
    root = _project_root_with_alembic()
    if root is None:
        return False, "alembic.ini not found (run from project root or install)"

    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
    except ImportError:
        return False, "alembic not installed"

    alembic_ini = root / "alembic.ini"
    cfg = Config(str(alembic_ini))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    head = heads[0] if heads else None
    if not head:
        return False, "no migration heads"

    url = get_database_url()
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as exc:  # noqa: BLE001
        return False, f"cannot read alembic_version: {exc}"
    finally:
        engine.dispose()

    if rev is None:
        return False, "alembic_version empty — run alembic upgrade head"
    if rev != head:
        return False, f"revision {rev!r} != head {head!r}"
    return True, f"at head {head}"


def _check_chroma_path() -> tuple[bool, str]:
    settings = get_settings()
    path = settings.vector.path.expanduser()
    parent = path.parent
    if not parent.exists():
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"cannot create vector parent: {exc}"
    if path.exists() and not os.access(path, os.W_OK):
        return False, f"path not writable: {path}"
    if not parent.exists() or not os.access(parent, os.W_OK):
        return False, f"parent not writable: {parent}"
    return True, str(path)


def _check_ollama() -> tuple[bool, str]:
    settings = get_settings()
    base = settings.ai.ollama.base_url.rstrip("/")
    url = f"{base}/api/tags"
    try:
        r = httpx.get(url, timeout=5.0)
    except Exception as exc:  # noqa: BLE001
        return False, f"cannot reach Ollama ({url}): {exc}"
    if r.status_code != 200:
        return False, f"Ollama HTTP {r.status_code} at {url}"
    return True, f"responding at {base}"


def _check_gmail_accounts() -> tuple[bool, str]:
    init_db()

    with get_session() as db:
        accounts = list(
            db.scalars(
                select(Account).where(Account.provider == "gmail", Account.is_active == 1).order_by(Account.id)
            ).all()
        )
    if not accounts:
        return False, "no active Gmail accounts (mailmind auth connect)"

    errors: list[str] = []
    for acc in accounts:
        try:
            creds = get_credentials(acc.email_address)
            service = build("gmail", "v1", credentials=creds, cache_discovery=False)
            service.users().getProfile(userId="me").execute()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{acc.email_address}: {exc}")

    if errors:
        return False, "; ".join(errors)
    return True, f"{len(accounts)} account(s) OK"


def run_doctor() -> None:
    """Print Rich table of environment checks."""
    rows: list[tuple[str, bool, str]] = []

    ok_db, db_detail = _check_database_file()
    rows.append(("SQLite DB path", ok_db, db_detail))

    ok_mig, mig_detail = _check_migrations_at_head()
    rows.append(("Alembic migrations (head)", ok_mig, mig_detail))

    ok_ch, ch_detail = _check_chroma_path()
    rows.append(("ChromaDB directory", ok_ch, ch_detail))

    ok_ollama, oll_detail = _check_ollama()
    rows.append(("Ollama API", ok_ollama, oll_detail))

    ok_gmail, gmail_detail = _check_gmail_accounts()
    rows.append(("Gmail credentials", ok_gmail, gmail_detail))

    table = Table(title="MailMind Doctor", show_lines=False)
    table.add_column("Check", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Detail", overflow="fold")

    all_ok = True
    for name, ok, detail in rows:
        all_ok = all_ok and ok
        status = "[green]PASS[/]" if ok else "[red]FAIL[/]"
        table.add_row(name, status, detail)

    console.print(table)
    if not all_ok:
        raise typer.Exit(code=1)
