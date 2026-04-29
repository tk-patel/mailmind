"""Database engine/session setup and initialization helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from mailmind.core.config import get_settings
from mailmind.models import Base
from mailmind.models.label import Label

DEFAULT_SYSTEM_LABELS = ("inbox", "archive", "trash", "review", "snooze")


def _sqlite_path() -> Path:
    settings = get_settings()
    db_path = settings.database.path.expanduser()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def get_database_url() -> str:
    return str(URL.create("sqlite", database=str(_sqlite_path())))


engine = create_engine(
    get_database_url(),
    future=True,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def _sqlite_pragma(dbapi_connection, connection_record) -> None:
    """Enable WAL so CLI/API/subprocess workers can read progress concurrently."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def set_sql_echo(enabled: bool) -> None:
    """Mirror executed SQL to stderr when verbose CLI mode is on."""
    engine.echo = bool(enabled)


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


@contextmanager
def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def seed_system_labels(session: Session) -> None:
    existing = {
        name
        for name in session.scalars(
            select(Label.name).where(Label.label_type == "system")
        ).all()
    }

    for label_name in DEFAULT_SYSTEM_LABELS:
        if label_name in existing:
            continue
        session.add(Label(name=label_name, label_type="system"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    with get_session() as session:
        seed_system_labels(session)
