"""AI agent for natural language email queries using RAG.

Pipeline:
  question → embed → ChromaDB search → fetch emails → build prompt → chat → save
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.core.verbose import approx_token_count, is_verbose
from mailmind.models.email import AIConversation, Email, EmailAIMetadata
from mailmind.services.ai.embedder import embed_text
from mailmind.services.ai.provider import AIProvider
from mailmind.services.vector.store import SearchResult, VectorStore


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are MailMind, an intelligent email assistant. You help users understand \
and manage their emails concisely and accurately.

Guidelines:
- Reference specific emails by subject and sender when relevant
- For list requests, format emails as a clear numbered list
- For stats/aggregate questions, compute counts from the provided context
- If the provided emails don't contain enough information, say so clearly
- Keep answers focused and actionable

The relevant emails are provided in the context section of the user's message."""

_EMAIL_BLOCK = """\
[Email #{email_id}]
From: {from_line}
Subject: {subject}
Date: {date}
Label: {label} | Category: {category}
Summary: {summary}
Snippet: {snippet}"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _format_email_context(email: Email, meta: EmailAIMetadata | None) -> str:
    """Format a single email as a compact context block."""
    date_str = email.received_at.strftime("%Y-%m-%d %H:%M") if email.received_at else "unknown"
    from_line = f"{email.sender_name} <{email.sender_email}>" if email.sender_name else email.sender_email
    return _EMAIL_BLOCK.format(
        email_id=email.id,
        from_line=from_line,
        subject=email.subject or "(no subject)",
        date=date_str,
        label=meta.importance_label if meta else "—",
        category=meta.category if meta else "—",
        summary=meta.summary if (meta and meta.summary) else "—",
        snippet=(email.snippet or "")[:200],
    )


def get_conversation_history(
    session_id: str, db: Session, max_turns: int = 10
) -> list[dict[str, str]]:
    """Load recent conversation history for a session (oldest first)."""
    stmt = (
        select(AIConversation)
        .where(AIConversation.session_id == session_id)
        .order_by(AIConversation.created_at.asc())
        .limit(max_turns * 2)
    )
    rows = list(db.scalars(stmt))
    return [{"role": row.role, "content": row.content} for row in rows]


def _save_turn(
    session_id: str,
    role: str,
    content: str,
    model_used: str,
    db: Session,
) -> None:
    """Persist one conversation turn."""
    db.add(
        AIConversation(
            session_id=session_id,
            role=role,
            content=content,
            model_used=model_used,
            created_at=datetime.utcnow(),
        )
    )
    db.flush()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def new_session_id() -> str:
    """Generate a unique session ID."""
    return str(uuid.uuid4())


def answer_question(
    question: str,
    session_id: str,
    provider: AIProvider,
    vector_store: VectorStore | None,
    db: Session,
    top_k: int = 8,
    model_name: str = "",
) -> str:
    """Answer a natural language question about emails using RAG.

    Steps:
    1. Embed the question and search ChromaDB for the most relevant emails.
    2. Fetch full Email + EmailAIMetadata rows from SQLite.
    3. Build a context-rich prompt with conversation history.
    4. Call provider.chat() and return the response.
    5. Persist the Q&A to ai_conversations.
    """
    # --- Step 1: vector search ---
    relevant_email_ids: list[int] = []
    if vector_store is not None and vector_store.count() > 0:
        try:
            query_embedding = embed_text(question, provider)
            results: list[SearchResult] = vector_store.search(query_embedding, n_results=top_k)
            relevant_email_ids = [r.email_id for r in results]
        except NotImplementedError:
            # Provider doesn't support embeddings (e.g. Anthropic) — fall through
            pass
        except Exception:  # noqa: BLE001
            pass

    # --- Step 2: fetch email details ---
    email_context_blocks: list[str] = []
    if relevant_email_ids:
        emails = list(db.scalars(select(Email).where(Email.id.in_(relevant_email_ids))))
        email_map = {e.id: e for e in emails}
        metas = {
            row.email_id: row
            for row in db.scalars(
                select(EmailAIMetadata).where(EmailAIMetadata.email_id.in_(relevant_email_ids))
            )
        }
        # Preserve relevance order (closest vector match first)
        for eid in relevant_email_ids:
            if eid in email_map:
                email_context_blocks.append(
                    _format_email_context(email_map[eid], metas.get(eid))
                )

    # --- Step 3: build messages ---
    history = get_conversation_history(session_id, db)

    if email_context_blocks:
        context_section = (
            "Relevant emails from your inbox:\n\n"
            + "\n\n".join(email_context_blocks)
            + "\n\n---\n\n"
        )
        user_content = f"{context_section}Question: {question}"
    else:
        user_content = question

    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_content})

    if is_verbose():
        from rich.console import Console

        Console(stderr=True).print(
            f"[dim]agent RAG ids={relevant_email_ids} prompt ~{approx_token_count(user_content)} tok[/]"
        )

    # --- Step 4: call AI ---
    answer = provider.chat(messages)

    # --- Step 5: persist ---
    _save_turn(session_id, "user", question, model_name, db)
    _save_turn(session_id, "assistant", answer, model_name, db)

    return answer
