# MailMind API Documentation

> **Base URL:** `http://127.0.0.1:8000/api/v1`  
> **Interactive docs:** `http://127.0.0.1:8000/docs` (Swagger UI)  
> **Alternative docs:** `http://127.0.0.1:8000/redoc`

## Starting the Server

```bash
# Activate virtualenv first
source .venv/bin/activate

# Start server on default port 8000
mailmind serve

# Start on a custom port
mailmind serve --port 3001

# Or use uvicorn directly (with auto-reload for development)
uvicorn mailmind.api.app:app --reload --port 8000
```

---

## Authentication

The API currently has **no token-based authentication** — it is designed to run locally on `127.0.0.1`. CORS is pre-configured for `http://localhost:3000` and `http://localhost:5173` (Nuxt / Vite dev servers).

---

## Global Response Conventions

| Code | Meaning |
|------|---------|
| `200` | Success |
| `201` | Resource created |
| `204` | Success, no body (DELETE) |
| `404` | Resource not found |
| `409` | Conflict (duplicate label name, etc.) |
| `422` | Validation error (FastAPI / Pydantic) |
| `500` | Internal server error |

---

## Endpoints

### Health

#### `GET /health`

Simple liveness check.

**Response**
```json
{ "status": "ok" }
```

---

### Accounts

Connected Gmail accounts.

#### `GET /api/v1/accounts`

List all connected Gmail accounts.

**Response** `200 AccountOut[]`
```json
[
  {
    "id": 1,
    "provider": "gmail",
    "email_address": "you@gmail.com",
    "display_name": "Your Name",
    "is_active": true,
    "created_at": "2026-04-01T10:00:00",
    "last_synced_at": "2026-04-28T09:00:00"
  }
]
```

---

#### `GET /api/v1/accounts/{account_id}`

Get a single account by ID.

**Path params:** `account_id` (integer)

**Response** `200 AccountOut` | `404`

---

#### `DELETE /api/v1/accounts/{account_id}`

Disconnect an account (revokes OAuth token, removes local data).

**Response** `204`

---

### Emails

#### `GET /api/v1/emails`

Return a paginated list of emails with optional filters.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | int | 50 | Max emails to return (1–500) |
| `offset` | int | 0 | Pagination offset |
| `label` | string | — | Filter by label name (`inbox`, `archive`, `trash`, `review`, or any custom label) |
| `sender` | string | — | Partial match on sender email |
| `since` | ISO datetime | — | Only emails received after this timestamp |
| `until` | ISO datetime | — | Only emails received before this timestamp |
| `search` | string | — | Substring search on subject or sender email |

**Response** `200 EmailListResponse`
```json
{
  "total": 142,
  "offset": 0,
  "limit": 50,
  "items": [
    {
      "id": 5,
      "account_id": 1,
      "provider_id": "18f...",
      "thread_id": "18f...",
      "subject": "Invoice #1042",
      "sender_name": "Acme Corp",
      "sender_email": "billing@acme.com",
      "recipients": "you@gmail.com",
      "received_at": "2026-04-27T14:22:00",
      "snippet": "Your invoice is attached...",
      "has_attachments": true,
      "size_bytes": 48320,
      "is_read": false,
      "fetched_at": "2026-04-28T08:00:00",
      "ai_metadata": {
        "summary": "Monthly invoice for $1,200 due May 1st.",
        "importance_label": "review",
        "importance_score": 0.85,
        "category": "transactional",
        "action_suggestion": "Pay before due date",
        "sentiment": "neutral",
        "topics": "['invoice', 'payment']",
        "embedding_id": "5",
        "model_used": "llama3.1:8b",
        "classified_at": "2026-04-28T08:05:00"
      },
      "labels": [
        { "id": 4, "name": "review", "label_type": "system", "applied_by": "ai" }
      ]
    }
  ]
}
```

**Example requests:**
```bash
# Inbox emails, newest 20
curl "http://localhost:8000/api/v1/emails?label=inbox&limit=20"

# Emails from a specific sender
curl "http://localhost:8000/api/v1/emails?sender=billing@acme.com"

# Emails received in the last 7 days
curl "http://localhost:8000/api/v1/emails?since=2026-04-21T00:00:00"

# Search by subject
curl "http://localhost:8000/api/v1/emails?search=invoice"
```

---

#### `GET /api/v1/emails/{email_id}`

Get a single email with AI metadata and labels.

**Response** `200 EmailOut` | `404`

---

#### `GET /api/v1/emails/{email_id}/summary`

Return only the AI-generated summary and action suggestion for an email.

**Response** `200`
```json
{
  "email_id": 5,
  "subject": "Invoice #1042",
  "summary": "Monthly invoice for $1,200 due May 1st.",
  "action_suggestion": "Pay before due date"
}
```

---

#### `POST /api/v1/emails/{email_id}/classify`

Trigger (re-)classification of a single email using the AI provider.

**Request body:**
```json
{
  "provider": "ollama",
  "model": "llama3.1:8b",
  "dry_run": false
}
```

All fields are optional. `dry_run: true` runs AI but skips DB writes.

**Response** `200`
```json
{
  "email_id": 5,
  "importance_label": "review",
  "importance_score": 0.85,
  "category": "transactional",
  "sentiment": "neutral",
  "summary": "Monthly invoice for $1,200 due May 1st.",
  "action_suggestion": "Pay before due date",
  "model_used": "llama3.1:8b",
  "dry_run": false
}
```

---

#### `GET /api/v1/emails/threads/{thread_id}`

Return all emails belonging to the same Gmail thread, ordered oldest first.

**Response** `200 EmailOut[]`

---

### Labels

#### `GET /api/v1/labels`

List all labels (system + user-defined), ordered by type and name.

**Response** `200 LabelOut[]`
```json
[
  { "id": 1, "name": "inbox",   "label_type": "system", "color": null, "description": null, "created_at": "..." },
  { "id": 2, "name": "archive", "label_type": "system", "color": null, "description": null, "created_at": "..." },
  { "id": 3, "name": "trash",   "label_type": "system", "color": null, "description": null, "created_at": "..." },
  { "id": 4, "name": "review",  "label_type": "system", "color": null, "description": null, "created_at": "..." },
  { "id": 5, "name": "snooze",  "label_type": "system", "color": null, "description": null, "created_at": "..." },
  { "id": 6, "name": "client",  "label_type": "user",   "color": "#3b82f6", "description": "Client emails", "created_at": "..." }
]
```

---

#### `POST /api/v1/labels`

Create a new user-defined label.

**Request body:**
```json
{
  "name": "client",
  "color": "#3b82f6",
  "description": "Client-related emails"
}
```

**Response** `201 LabelOut` | `409 (duplicate name)`

---

#### `DELETE /api/v1/labels/{label_id}`

Delete a user-defined label. Returns `403` if you try to delete a system label.

**Response** `204` | `403` | `404`

---

#### `POST /api/v1/labels/{label_id}/apply`

Apply an existing label to a list of email IDs.

**Request body:**
```json
{
  "email_ids": [1, 5, 12, 33],
  "applied_by": "manual"
}
```

`applied_by` can be `"manual"`, `"api"`, `"rule"`, or `"ai"`.

**Response** `200`
```json
{
  "label_id": 6,
  "applied_count": 3,
  "skipped_count": 1
}
```

---

### Rules

Labeling rules are evaluated in priority order (lower number = higher priority).

#### `GET /api/v1/rules`

List all rules ordered by priority.

**Response** `200 RuleOut[]`
```json
[
  {
    "id": 1,
    "name": "Archive newsletters",
    "priority": 10,
    "is_active": true,
    "sender_contains": "newsletter",
    "subject_contains": null,
    "body_contains": null,
    "sender_not_contains": null,
    "older_than_days": null,
    "apply_label": "archive",
    "also_apply_label": null,
    "stop_processing": true,
    "created_at": "2026-04-01T00:00:00"
  }
]
```

---

#### `POST /api/v1/rules`

Create a new labeling rule.

**Request body:**
```json
{
  "name": "Archive newsletters",
  "priority": 10,
  "sender_contains": "newsletter",
  "apply_label": "archive",
  "stop_processing": true
}
```

Available condition fields: `sender_contains`, `subject_contains`, `body_contains`, `sender_not_contains`, `older_than_days`. All are AND'd together. At least one condition is required for a rule to match.

**Response** `201 RuleOut`

---

#### `PUT /api/v1/rules/{rule_id}`

Update an existing rule (partial update — only provided fields change).

**Request body:**
```json
{
  "is_active": false,
  "priority": 5
}
```

**Response** `200 RuleOut` | `404`

---

#### `DELETE /api/v1/rules/{rule_id}`

Delete a rule permanently.

**Response** `204` | `404`

---

#### `POST /api/v1/rules/preview`

Dry-run all active rules against recent emails and preview what would be labeled.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | int | 100 | Max emails to evaluate |

**Response** `200`
```json
{
  "total_checked": 100,
  "total_matched": 12,
  "matches": [
    {
      "email_id": 7,
      "subject": "Your weekly digest",
      "sender_email": "digest@substack.com",
      "matched_rule_id": 1,
      "matched_rule_name": "Archive newsletters",
      "would_apply_label": "archive",
      "would_also_apply": null
    }
  ]
}
```

---

### Actions

Batch Gmail operations (trash / archive) with audit trail.

> **Safety:** Always set `dry_run: true` first to preview affected emails. Live Gmail mutations require `dry_run: false`.

#### `POST /api/v1/actions/trash`

Move emails to Gmail trash.

**Request body:**
```json
{
  "label": "trash",
  "limit": 50,
  "dry_run": true
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email_ids` | int[] | No | Specific email IDs to trash. If omitted, uses `label` filter. |
| `label` | string | No | Label to target (default: `"trash"`) |
| `limit` | int | No | Cap on how many emails to process |
| `dry_run` | bool | Yes | `true` = preview only, `false` = call Gmail API |

**Response** `200`
```json
{
  "batch_id": "a3f4-...",
  "action": "trash",
  "succeeded": 0,
  "failed": 0,
  "skipped": 23,
  "dry_run": true
}
```

---

#### `POST /api/v1/actions/archive`

Archive emails (remove from Gmail inbox).

Same request/response shape as `/trash`. Default label filter: `"archive"`.

---

#### `GET /api/v1/actions/batches`

List recent batch jobs with aggregate counts.

**Query params:** `limit` (default 20, max 100)

**Response** `200 BatchStatusResponse[]` — each item contains `batch_id`, counts, and an `entries` array of individual log rows.

---

#### `GET /api/v1/actions/batches/{batch_id}`

Get detailed status for a specific batch job.

**Response** `200`
```json
{
  "batch_id": "a3f4-...",
  "total": 5,
  "succeeded": 4,
  "failed": 1,
  "skipped": 0,
  "pending": 0,
  "entries": [
    {
      "id": 101,
      "email_id": 12,
      "action_type": "trash",
      "source": "api",
      "dry_run": false,
      "status": "success",
      "error_msg": null,
      "batch_id": "a3f4-...",
      "executed_at": "2026-04-28T09:01:00",
      "subject": "Old newsletter"
    }
  ]
}
```

---

### Stats

#### `GET /api/v1/stats`

Compute and return email dashboard statistics. Saves a snapshot row to the database.

**Query params:**

| Param | Type | Description |
|-------|------|-------------|
| `since` | ISO datetime string | Count only emails received after this cutoff |

**Response** `200`
```json
{
  "snapshot_at": "2026-04-28T10:00:00",
  "total_emails": 350,
  "inbox_count": 42,
  "archive_count": 280,
  "trash_count": 15,
  "review_count": 8,
  "unclassified": 5,
  "processed_today": 30,
  "top_senders": [
    { "email": "newsletter@medium.com", "count": 24 },
    { "email": "billing@github.com", "count": 12 }
  ],
  "top_categories": [
    { "category": "newsletter", "count": 120 },
    { "category": "transactional", "count": 85 }
  ]
}
```

**Example:**
```bash
# Stats for the last 7 days
curl "http://localhost:8000/api/v1/stats?since=2026-04-21T00:00:00"
```

---

#### `GET /api/v1/stats/senders`

Return top senders by email count.

**Query params:** `limit` (default 10, max 100), `since` (ISO datetime)

**Response** `200`
```json
{
  "since": null,
  "senders": [
    { "email": "newsletter@medium.com", "count": 24 },
    { "email": "billing@github.com", "count": 12 }
  ]
}
```

---

#### `GET /api/v1/stats/categories`

Return email count breakdown by AI-classified category.

**Query params:** `since` (ISO datetime)

**Response** `200`
```json
{
  "since": null,
  "categories": [
    { "category": "newsletter", "count": 120 },
    { "category": "transactional", "count": 85 },
    { "category": "work", "count": 62 },
    { "category": "personal", "count": 30 }
  ]
}
```

---

### AI Query

Natural language question answering over your email data using RAG (retrieval-augmented generation).

#### `POST /api/v1/query`

Ask a question about your emails. Returns an AI-generated answer with context from relevant emails.

**Request body:**
```json
{
  "question": "What invoices do I have from last month?",
  "session_id": null,
  "provider": null,
  "model": null,
  "top_k": 8
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `question` | string | Yes | Natural language question |
| `session_id` | string | No | Resume an existing conversation. If omitted, a new session is created. |
| `provider` | string | No | Override AI provider (`ollama`, `openai`, `anthropic`, `lmstudio`) |
| `model` | string | No | Override model name |
| `top_k` | int | No | Number of emails to retrieve from vector store (default 8, max 20) |

**Response** `200`
```json
{
  "answer": "You have 3 invoices from March 2026:\n1. Acme Corp — $1,200 (due Apr 1)\n2. GitHub — $8/month subscription\n3. AWS — $142.30 usage bill",
  "session_id": "3a9f-...",
  "question": "What invoices do I have from last month?"
}
```

**Multi-turn example:**
```bash
# First turn
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"question": "Who emails me most?"}'

# Continue the conversation using the returned session_id
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What did they send last week?", "session_id": "3a9f-..."}'
```

**Sample questions:**
- `"What are my most recent unread emails?"`
- `"Summarize emails from this week"`
- `"Who emails me the most?"`
- `"Are there any urgent emails I need to respond to?"`
- `"Show invoices or receipts from this month"`

---

#### `GET /api/v1/query/sessions/{session_id}`

Return the full conversation history for a session.

**Response** `200`
```json
{
  "session_id": "3a9f-...",
  "turns": [
    {
      "id": 1,
      "role": "user",
      "content": "Who emails me most?",
      "model_used": "llama3.1:8b",
      "created_at": "2026-04-28T10:05:00"
    },
    {
      "id": 2,
      "role": "assistant",
      "content": "The sender who emails you most is newsletter@medium.com with 24 emails.",
      "model_used": "llama3.1:8b",
      "created_at": "2026-04-28T10:05:03"
    }
  ]
}
```

---

### Config

#### `GET /api/v1/config/models`

List configured AI providers and their current models.

**Response** `200`
```json
{
  "default_provider": "ollama",
  "default_model": "llama3.1:8b",
  "available": [
    { "provider": "ollama",    "model": "llama3.1:8b",          "description": "Local Ollama model (requires Ollama running at base_url)" },
    { "provider": "lmstudio",  "model": "—",                    "description": "LM Studio OpenAI-compatible local server" },
    { "provider": "openai",    "model": "gpt-4o-mini",          "description": "OpenAI API (requires OPENAI_API_KEY)" },
    { "provider": "anthropic", "model": "claude-3-haiku-20240307", "description": "Anthropic API (requires ANTHROPIC_API_KEY)" }
  ]
}
```

---

#### `PUT /api/v1/config/model`

Set the active AI provider and model for this server session.

> Note: This is an in-memory change. Use `~/.mailmind/config.toml` or `MAILMIND_AI__*` env vars for permanent config.

**Request body:**
```json
{
  "provider": "openai",
  "model": "gpt-4o"
}
```

**Response** `200 ModelsResponse`

---

## Data Types Reference

### EmailOut

| Field | Type | Notes |
|-------|------|-------|
| `id` | int | Database ID |
| `account_id` | int | Linked account |
| `provider_id` | string | Gmail message ID |
| `thread_id` | string? | Gmail thread ID |
| `subject` | string? | Email subject |
| `sender_name` | string? | Display name |
| `sender_email` | string | Sender email address |
| `recipients` | string? | To field (raw) |
| `received_at` | datetime | When received |
| `snippet` | string? | Short preview (150 chars) |
| `has_attachments` | bool | |
| `size_bytes` | int? | Total message size |
| `is_read` | bool | Read status |
| `fetched_at` | datetime | When synced locally |
| `ai_metadata` | AIMetadataOut? | AI classification results |
| `labels` | LabelMiniOut[] | Applied labels |

### AIMetadataOut

| Field | Type | Values |
|-------|------|--------|
| `importance_label` | string | `inbox`, `archive`, `trash`, `review` |
| `importance_score` | float | 0.0–1.0 confidence |
| `category` | string | `newsletter`, `transactional`, `personal`, `work`, `promotional`, `notification` |
| `sentiment` | string | `positive`, `neutral`, `negative`, `urgent` |
| `summary` | string? | AI-generated 1–2 sentence summary |
| `action_suggestion` | string? | Recommended action |
| `topics` | string? | JSON list of topics |
| `model_used` | string? | Model that classified this email |
| `classified_at` | datetime | When classified |

---

## JavaScript / TypeScript Quick Start

```typescript
const BASE = 'http://localhost:8000/api/v1';

// List inbox emails
const resp = await fetch(`${BASE}/emails?label=inbox&limit=20`);
const { total, items } = await resp.json();

// Ask a question
const qResp = await fetch(`${BASE}/query`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ question: 'What are my most important emails today?' }),
});
const { answer, session_id } = await qResp.json();

// Continue the conversation
const followUp = await fetch(`${BASE}/query`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ question: 'Which ones need a reply?', session_id }),
});

// Get dashboard stats
const stats = await fetch(`${BASE}/stats`).then(r => r.json());
console.log(`Total: ${stats.total_emails}, Inbox: ${stats.inbox_count}`);

// Poll a classification batch job started via POST /classification-jobs
const jobResp = await fetch(`${BASE}/classification-jobs/42`);
const job = await jobResp.json();
console.log(job.status, job.emails_processed, '/', job.emails_total);

// Dry-run trash of all "trash"-labeled emails
const batch = await fetch(`${BASE}/actions/trash`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ label: 'trash', dry_run: true }),
});
const { batch_id, skipped } = await batch.json();
```

---

## Classification batch jobs

Batch classify runs (**same pipeline as `mailmind classify`**: AI classify → embeddings → rules) are persisted in SQLite (`classification_jobs`). Each POST creates a **new row** so dashboards can show history and live progress (`pending` → `running` → `completed` \| `failed`).

Apply migrations so the table exists:

```bash
alembic upgrade head
```

### `POST /api/v1/classification-jobs`

Enqueue a worker subprocess (`python -m mailmind.classification_job_worker <id>`). Returns **201** with the initial job snapshot (`status`: usually `pending`, then transitions when the worker starts).

**Request body**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `scan_all` | bool | `false` | Same as CLI `--all`. |
| `row_limit` | int \| null | null | Max emails when `scan_all` is false; defaults to **10** if omitted. |
| `email_id` | int \| null | null | Single-email mode. |
| `dry_run` | bool | `false` | Run model without persisting email writes. |
| `reclassify` | bool | `false` | Include mail that already has AI metadata. |
| `classify_only` | bool | `false` | Skip embeddings + rule pass after classify. |
| `provider` | string \| null | — | Override AI provider. |
| `model` | string \| null | — | Override model name. |

**Example**

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/classification-jobs \
  -H 'Content-Type: application/json' \
  -d '{"scan_all":false,"row_limit":25,"classify_only":false}'
```

---

### `GET /api/v1/classification-jobs`

Paginated list of jobs (newest first).

**Query params**

| Param | Default | Description |
|-------|---------|-------------|
| `limit` | 50 | Page size (1–500). |
| `offset` | 0 | Pagination offset. |

**Response** `200 ClassificationJobListResponse`

```json
{
  "total": 15,
  "offset": 0,
  "limit": 50,
  "items": [
    {
      "id": 3,
      "status": "running",
      "trigger_source": "api",
      "created_at": "2026-04-28T12:00:00",
      "started_at": "2026-04-28T12:00:01",
      "completed_at": null,
      "scan_all": false,
      "row_limit": 25,
      "email_id": null,
      "dry_run": false,
      "reclassify": false,
      "classify_only": false,
      "provider_override": null,
      "model_override": null,
      "emails_total": 25,
      "emails_processed": 10,
      "emails_succeeded": 10,
      "emails_failed": 0,
      "embeddings_created": 0,
      "embedding_errors": 0,
      "rule_matches": 0,
      "error_message": null
    }
  ]
}
```

---

### `GET /api/v1/classification-jobs/{job_id}`

Poll a single job by ID (**404** if missing). Use while `status` is `pending` or `running`.

**Response** `200` — same shape as one element of `items` above.

---

## Environment Variables

| Variable | Description |
|----------|-------------|
| `MAILMIND_AI__DEFAULT_PROVIDER` | `ollama` \| `openai` \| `anthropic` \| `lmstudio` |
| `MAILMIND_AI__DEFAULT_MODEL` | Model name override |
| `MAILMIND_AI__OPENAI__API_KEY` | OpenAI API key |
| `MAILMIND_AI__ANTHROPIC__API_KEY` | Anthropic API key |
| `MAILMIND_AI__OLLAMA__BASE_URL` | Ollama server URL (default: `http://localhost:11434`) |
| `MAILMIND_DATABASE__PATH` | SQLite database path (default: `~/.mailmind/mailmind.db`) |
| `MAILMIND_VECTOR__PATH` | ChromaDB storage path (default: `~/.mailmind/chroma_db`) |
