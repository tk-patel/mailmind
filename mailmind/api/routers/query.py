"""Query routes — AI natural language question answering."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db, get_provider_dep, get_vector_store_dep
from mailmind.api.schemas import (
    ConversationHistoryResponse,
    ConversationTurn,
    QueryRequest,
    QueryResponse,
)
from mailmind.models.email import AIConversation
from mailmind.services.ai.agent import answer_question, new_session_id
from mailmind.services.ai.provider import AIProvider
from mailmind.services.vector.store import VectorStore

router = APIRouter(prefix="/query", tags=["AI Query"])


@router.post("", response_model=QueryResponse, summary="Ask a question about your emails")
def query_emails(
    body: QueryRequest,
    db: Session = Depends(get_db),
    default_provider: AIProvider = Depends(get_provider_dep),
    vector_store: VectorStore = Depends(get_vector_store_dep),
) -> QueryResponse:
    """Submit a natural language question. Returns an AI-generated answer with email context.

    Optionally provide a ``session_id`` to continue an existing conversation (multi-turn).
    A new ``session_id`` is generated if one is not provided.
    """
    from mailmind.core.config import get_settings
    from mailmind.services.ai.provider import get_provider

    settings = get_settings()

    if body.provider or body.model:
        from copy import deepcopy
        ai_settings = deepcopy(settings.ai)
        if body.provider:
            ai_settings.default_provider = body.provider
        if body.model:
            ai_settings.default_model = body.model
        provider = get_provider(ai_settings)
    else:
        provider = default_provider

    model_name = settings.ai.resolved_model(body.model)
    session_id = body.session_id or new_session_id()

    answer = answer_question(
        question=body.question,
        session_id=session_id,
        provider=provider,
        vector_store=vector_store,
        db=db,
        top_k=body.top_k,
        model_name=model_name,
    )

    return QueryResponse(
        answer=answer,
        session_id=session_id,
        question=body.question,
    )


@router.get("/sessions/{session_id}", response_model=ConversationHistoryResponse, summary="Get conversation history")
def get_session(session_id: str, db: Session = Depends(get_db)) -> ConversationHistoryResponse:
    """Return the full conversation history for a given session ID."""
    turns = list(
        db.scalars(
            select(AIConversation)
            .where(AIConversation.session_id == session_id)
            .order_by(AIConversation.created_at.asc())
        )
    )
    if not turns:
        raise HTTPException(status_code=404, detail="Session not found.")

    return ConversationHistoryResponse(
        session_id=session_id,
        turns=[ConversationTurn.model_validate(t) for t in turns],
    )
