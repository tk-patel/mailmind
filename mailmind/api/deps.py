"""FastAPI dependency injection helpers."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from mailmind.core.config import Settings, get_settings
from mailmind.core.database import SessionLocal
from mailmind.services.ai.provider import AIProvider, get_provider
from mailmind.services.vector.store import VectorStore


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session, committing on success and rolling back on error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_settings_dep() -> Settings:
    return get_settings()


def get_provider_dep(settings: Settings = Depends(get_settings_dep)) -> AIProvider:
    """Return the configured AI provider (uses default from settings)."""
    return get_provider(settings.ai)


def get_vector_store_dep(
    settings: Settings = Depends(get_settings_dep),
) -> VectorStore:
    """Return a persistent ChromaDB vector store instance."""
    return VectorStore(persist_path=settings.vector.path.expanduser())
