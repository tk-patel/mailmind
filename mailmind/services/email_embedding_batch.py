"""Batch embedding for classified emails missing vector IDs."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.email import Email, EmailAIMetadata
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import AIProvider
from mailmind.services.vector.store import VectorStore
from mailmind.utils.html_parser import clean_email_body


def fetch_pending_embedding_emails(
    db: Session,
    *,
    only_email_ids: Sequence[int] | frozenset[int] | None = None,
    limit: int | None = None,
    all_matching: bool = False,
) -> list[Email]:
    """Return classified emails that lack ``embedding_id``, newest first."""
    stmt = (
        select(Email)
        .join(EmailAIMetadata, Email.id == EmailAIMetadata.email_id)
        .where(EmailAIMetadata.embedding_id.is_(None))
        .order_by(Email.received_at.desc())
    )
    if only_email_ids is not None:
        ids = frozenset(only_email_ids)
        if not ids:
            return []
        stmt = stmt.where(Email.id.in_(ids))
    if limit is not None and not all_matching:
        stmt = stmt.limit(limit)

    return list(db.scalars(stmt))


def embed_email_rows(
    db: Session,
    ai_provider: AIProvider,
    vector_store: VectorStore,
    emails: Sequence[Email],
    *,
    progress_tick: Callable[[], None] | None = None,
    on_embed_error: Callable[[Email, Exception], None] | None = None,
) -> tuple[int, int]:
    """Embed the given email rows (must already match pending-embedding criteria)."""
    embedded_count = 0
    error_count = 0

    for email_row in emails:
        try:
            meta = db.scalar(
                select(EmailAIMetadata).where(EmailAIMetadata.email_id == email_row.id)
            )
            if meta is None:
                continue

            body = clean_email_body(email_row.body_text, email_row.body_html)
            embedding_text = f"{email_row.subject or ''}\n\n{body}"

            embedding_vector = embed_text(embedding_text, ai_provider, max_chars=8000)

            embedding_id = vector_store.upsert_email(
                email_id=email_row.id,
                text=embedding_text[:2000],
                embedding=embedding_vector,
                metadata={
                    "sender_email": email_row.sender_email,
                    "received_at": str(email_row.received_at),
                    "importance_label": meta.importance_label or "inbox",
                    "category": meta.category or "notification",
                },
            )

            meta.embedding_id = embedding_id
            db.flush()
            embedded_count += 1
        except Exception as exc:  # noqa: BLE001
            error_count += 1
            if on_embed_error is not None:
                on_embed_error(email_row, exc)
        if progress_tick is not None:
            progress_tick()

    return (embedded_count, error_count)


def embed_pending_emails(
    db: Session,
    ai_provider: AIProvider,
    vector_store: VectorStore,
    *,
    only_email_ids: Sequence[int] | frozenset[int] | None = None,
    limit: int | None = None,
    all_matching: bool = False,
    progress_tick: Callable[[], None] | None = None,
) -> tuple[int, int]:
    """Embed classified emails that do not yet have ``embedding_id``.

    Mirrors ``mailmind embed`` selection semantics:

    - ``only_email_ids``: restrict to these email IDs (still requires AI metadata row).
    - ``limit`` / ``all_matching``: when ``only_email_ids`` is omitted, same as CLI
      ``--limit`` / ``--all`` (no SQL limit when ``all_matching`` is true).

    Returns ``(embedded_count, error_count)``.
    """
    emails = fetch_pending_embedding_emails(
        db,
        only_email_ids=only_email_ids,
        limit=limit,
        all_matching=all_matching,
    )
    return embed_email_rows(
        db,
        ai_provider,
        vector_store,
        emails,
        progress_tick=progress_tick,
    )
