"""Pydantic request and response schemas for the MailMind REST API.

All routes under /api/v1 use these models for serialization and validation.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared / utility
# ---------------------------------------------------------------------------


class MessageResponse(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


class AccountOut(BaseModel):
    id: int
    provider: str
    email_address: str
    display_name: str | None
    is_active: bool
    created_at: datetime
    last_synced_at: datetime | None

    model_config = {"from_attributes": True}


class AccountConnectRequest(BaseModel):
    """Trigger a new Gmail OAuth flow (server opens browser / returns auth URL)."""
    email_hint: str | None = Field(None, description="Optional hint to pre-fill the Gmail sign-in page.")


class AccountConnectResponse(BaseModel):
    message: str
    account: AccountOut | None = None


# ---------------------------------------------------------------------------
# Emails
# ---------------------------------------------------------------------------


class AIMetadataOut(BaseModel):
    summary: str | None
    importance_label: str | None
    importance_score: float | None
    category: str | None
    action_suggestion: str | None
    sentiment: str | None
    topics: str | None
    embedding_id: str | None
    model_used: str | None
    classified_at: datetime | None

    model_config = {"from_attributes": True}


class LabelMiniOut(BaseModel):
    id: int
    name: str
    label_type: str
    applied_by: str | None = None

    model_config = {"from_attributes": True}


class EmailOut(BaseModel):
    id: int
    account_id: int
    provider_id: str
    thread_id: str | None
    subject: str | None
    sender_name: str | None
    sender_email: str
    recipients: str | None
    received_at: datetime
    snippet: str | None
    has_attachments: bool
    size_bytes: int | None
    is_read: bool
    fetched_at: datetime
    ai_metadata: AIMetadataOut | None = None
    labels: list[LabelMiniOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class EmailListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: list[EmailOut]


class EmailSummaryResponse(BaseModel):
    email_id: int
    subject: str | None
    summary: str | None
    action_suggestion: str | None


class ClassifyEmailRequest(BaseModel):
    provider: str | None = None
    model: str | None = None
    dry_run: bool = False


class ClassifyEmailResponse(BaseModel):
    email_id: int
    importance_label: str
    importance_score: float
    category: str
    sentiment: str
    summary: str
    action_suggestion: str
    model_used: str
    dry_run: bool


# ---------------------------------------------------------------------------
# Classification jobs (batch classify pipeline — tracked runs)
# ---------------------------------------------------------------------------


class ClassificationJobCreate(BaseModel):
    """Enqueue the same classify pipeline as ``mailmind classify`` (runs in a subprocess)."""

    scan_all: bool = Field(False, description="Process every eligible email (same as CLI --all).")
    row_limit: int | None = Field(
        None,
        ge=1,
        description="Max emails when scan_all is false (defaults to 10 if omitted).",
    )
    email_id: int | None = Field(None, description="Single-email mode.")
    dry_run: bool = False
    reclassify: bool = False
    classify_only: bool = False
    provider: str | None = None
    model: str | None = None


class ClassificationJobOut(BaseModel):
    id: int
    status: str
    trigger_source: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    scan_all: bool
    row_limit: int | None
    email_id: int | None
    dry_run: bool
    reclassify: bool
    classify_only: bool
    provider_override: str | None
    model_override: str | None
    emails_total: int
    emails_processed: int
    emails_succeeded: int
    emails_failed: int
    embeddings_created: int
    embedding_errors: int
    rule_matches: int
    error_message: str | None

    model_config = {"from_attributes": False}


class ClassificationJobListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: list[ClassificationJobOut]


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class LabelOut(BaseModel):
    id: int
    name: str
    label_type: str
    color: str | None
    description: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LabelCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    color: str | None = None
    description: str | None = None


class LabelApplyRequest(BaseModel):
    email_ids: list[int] = Field(..., min_length=1)
    applied_by: str = Field("manual", description="Who applied the label (manual/api/rule/ai)")


class LabelApplyResponse(BaseModel):
    label_id: int
    applied_count: int
    skipped_count: int


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


class RuleOut(BaseModel):
    id: int
    name: str
    priority: int
    is_active: bool
    sender_contains: str | None
    subject_contains: str | None
    body_contains: str | None
    sender_not_contains: str | None
    older_than_days: int | None
    apply_label: str
    also_apply_label: str | None
    stop_processing: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RuleCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    priority: int = Field(50, ge=1, le=999)
    sender_contains: str | None = None
    subject_contains: str | None = None
    body_contains: str | None = None
    sender_not_contains: str | None = None
    older_than_days: int | None = Field(None, ge=1)
    apply_label: str = Field(..., min_length=1)
    also_apply_label: str | None = None
    stop_processing: bool = False


class RuleUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    priority: int | None = Field(None, ge=1, le=999)
    is_active: bool | None = None
    sender_contains: str | None = None
    subject_contains: str | None = None
    body_contains: str | None = None
    sender_not_contains: str | None = None
    older_than_days: int | None = Field(None, ge=1)
    apply_label: str | None = None
    also_apply_label: str | None = None
    stop_processing: bool | None = None


class RulePreviewMatch(BaseModel):
    email_id: int
    subject: str | None
    sender_email: str
    matched_rule_id: int
    matched_rule_name: str
    would_apply_label: str
    would_also_apply: str | None


class RulePreviewResponse(BaseModel):
    total_checked: int
    total_matched: int
    matches: list[RulePreviewMatch]


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


class ActionRequest(BaseModel):
    email_ids: list[int] | None = Field(
        None, description="Specific email IDs to act on. If omitted, uses label filter."
    )
    label: str | None = Field(
        None, description="Apply action to all emails with this label."
    )
    limit: int | None = Field(None, ge=1, description="Max emails to process.")
    dry_run: bool = Field(True, description="Preview without making Gmail API calls.")


class ActionResponse(BaseModel):
    batch_id: str
    action: str
    succeeded: int
    failed: int
    skipped: int
    dry_run: bool


class ActionLogOut(BaseModel):
    id: int
    email_id: int | None
    action_type: str
    source: str
    dry_run: bool
    status: str
    error_msg: str | None
    batch_id: str | None
    executed_at: datetime
    subject: str | None = None

    model_config = {"from_attributes": True}


class BatchStatusResponse(BaseModel):
    batch_id: str
    total: int
    succeeded: int
    failed: int
    skipped: int
    pending: int
    entries: list[ActionLogOut]


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------


class SenderStat(BaseModel):
    email: str
    count: int


class CategoryStat(BaseModel):
    category: str
    count: int


class StatsResponse(BaseModel):
    snapshot_at: datetime | None
    total_emails: int
    inbox_count: int
    archive_count: int
    trash_count: int
    review_count: int
    unclassified: int
    processed_today: int
    top_senders: list[SenderStat]
    top_categories: list[CategoryStat]


class SendersResponse(BaseModel):
    since: str | None
    senders: list[SenderStat]


class CategoriesResponse(BaseModel):
    since: str | None
    categories: list[CategoryStat]


# ---------------------------------------------------------------------------
# Query / AI Agent
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Natural language question about your emails.")
    session_id: str | None = Field(None, description="Session ID for multi-turn conversations.")
    provider: str | None = None
    model: str | None = None
    top_k: int = Field(8, ge=1, le=20, description="Number of emails to retrieve from vector store.")


class QueryResponse(BaseModel):
    answer: str
    session_id: str
    question: str


class ConversationTurn(BaseModel):
    id: int
    role: str
    content: str
    model_used: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationHistoryResponse(BaseModel):
    session_id: str
    turns: list[ConversationTurn]


# ---------------------------------------------------------------------------
# Config / Models
# ---------------------------------------------------------------------------


class ModelInfo(BaseModel):
    provider: str
    model: str
    description: str


class ModelsResponse(BaseModel):
    default_provider: str
    default_model: str
    available: list[ModelInfo]


class SetModelRequest(BaseModel):
    provider: str = Field(..., description="Provider name: ollama, openai, anthropic, lmstudio")
    model: str = Field(..., min_length=1)
