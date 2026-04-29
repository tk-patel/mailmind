"""Shared pytest fixtures."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from mailmind.models import Base
from mailmind.models.label import Label


@pytest.fixture
def db_session() -> Session:
    """In-memory SQLite session with schema + system labels."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    session = SessionLocal()

    system_names = ("inbox", "archive", "trash", "review", "snooze")
    for name in system_names:
        session.add(Label(name=name, label_type="system"))
    session.commit()

    yield session

    session.close()
