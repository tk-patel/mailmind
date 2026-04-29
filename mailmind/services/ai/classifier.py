"""Email classification service.

Orchestrates prompt construction → AI call → Pydantic parse → DB persist.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.email import Email, EmailAIMetadata, EmailLabel
from mailmind.models.label import Label
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import AIProvider, ClassificationResult, build_prompt
from mailmind.services.vector.store import VectorStore
from mailmind.utils.html_parser import clean_email_body


@dataclass
class ClassifyResult:
    email_id: int
    subject: str
    sender_email: str
    importance_label: str
    category: str
    sentiment: str
    importance_score: float
    summary: str
    action_suggestion: str
    model_used: str
    dry_run: bool = False
    error: str | None = None


def _get_or_create_label(name: str, db: Session) -> Label:
    """Fetch an existing label by name or create a user label on the fly."""
    label = db.scalar(select(Label).where(Label.name == name))
    if label is None:
        label = Label(name=name, label_type="user")
        db.add(label)
        db.flush()
    return label


def _apply_label(email: Email, label_name: str, db: Session) -> None:
    """Attach a label to an email (upsert — no duplicate rows)."""
    label = _get_or_create_label(label_name, db)
    existing = db.scalar(
        select(EmailLabel).where(
            EmailLabel.email_id == email.id,
            EmailLabel.label_id == label.id,
        )
    )
    if existing is None:
        db.add(
            EmailLabel(
                email_id=email.id,
                label_id=label.id,
                applied_by="ai",
            )
        )


def classify_email(
    email: Email,
    provider: AIProvider,
    db: Session,
    model_name: str = "",
    dry_run: bool = False,
    vector_store: VectorStore | None = None,
) -> ClassifyResult:
    """Classify a single email, persist results, and return a summary row.

    When ``dry_run=True`` the classification runs but nothing is written to DB.
    If ``vector_store`` is provided, also generates and stores embeddings.
    """
    body = clean_email_body(email.body_text, email.body_html)
    prompt_text = build_prompt(
        sender_name=email.sender_name or "",
        sender_email=email.sender_email,
        subject=email.subject or "",
        received_at=str(email.received_at),
        body=body,
        max_body_chars=1800,  # keep total prompt well within 4096 token models
    )

    try:
        result: ClassificationResult = provider.classify(prompt_text)
        error: str | None = None
    except Exception as exc:  # noqa: BLE001
        result = ClassificationResult()
        error = str(exc)

    classify_result = ClassifyResult(
        email_id=email.id,
        subject=email.subject or "",
        sender_email=email.sender_email,
        importance_label=result.importance_label,
        category=result.category,
        sentiment=result.sentiment,
        importance_score=result.importance_score,
        summary=result.summary,
        action_suggestion=result.action_suggestion,
        model_used=model_name,
        dry_run=dry_run,
        error=error,
    )

    if dry_run:
        return classify_result

    # Persist AI metadata (upsert)
    meta = db.scalar(
        select(EmailAIMetadata).where(EmailAIMetadata.email_id == email.id)
    )
    if meta is None:
        meta = EmailAIMetadata(email_id=email.id)
        db.add(meta)

    meta.summary = result.summary
    meta.importance_label = result.importance_label
    meta.importance_score = result.importance_score
    meta.category = result.category
    meta.action_suggestion = result.action_suggestion
    meta.sentiment = result.sentiment
    meta.topics = str(result.topics)
    meta.entities = result.entities.model_dump_json()
    meta.model_used = model_name
    meta.classified_at = datetime.utcnow()

    # Apply label
    _apply_label(email, result.importance_label, db)

    # Generate and store embedding if vector store is provided
    if vector_store is not None:
        try:
            # Build embedding text from subject + body
            embedding_text = f"{email.subject or ''}\n\n{body}"
            embedding_vector = embed_text(embedding_text, provider, max_chars=8000)
            
            # Store in ChromaDB with metadata
            embedding_id = vector_store.upsert_email(
                email_id=email.id,
                text=embedding_text[:2000],  # Store truncated text for reference
                embedding=embedding_vector,
                metadata={
                    "sender_email": email.sender_email,
                    "received_at": str(email.received_at),
                    "importance_label": result.importance_label,
                    "category": result.category,
                },
            )
            
            # Save embedding_id back to metadata row
            meta.embedding_id = embedding_id
        except Exception:  # noqa: BLE001
            # Don't fail classification if embedding fails
            pass

    db.flush()
    return classify_result


def get_unclassified_emails(db: Session, limit: int | None = None) -> list[Email]:
    """Return emails that have no AI metadata row yet."""
    stmt = (
        select(Email)
        .outerjoin(EmailAIMetadata, Email.id == EmailAIMetadata.email_id)
        .where(EmailAIMetadata.id.is_(None))
        .order_by(Email.received_at.desc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt))


def get_all_emails(db: Session, limit: int | None = None) -> list[Email]:
    """Return all emails ordered by received_at desc."""
    stmt = select(Email).order_by(Email.received_at.desc())
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt))
