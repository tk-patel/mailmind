# MailMind — AI-Powered Email Assistant CLI
## Cursor Agent Build Plan

## 1. Project Structure

```
mailmind/
├── mailmind/
│   ├── __init__.py
│   ├── cli/
│   │   ├── __init__.py
│   │   ├── main.py              # Typer app entry point
│   │   ├── auth.py              # auth connect/status commands
│   │   ├── fetch.py             # fetch commands
│   │   ├── label.py             # label/classify commands
│   │   ├── action.py            # trash/archive/run commands
│   │   ├── query.py             # AI natural language query commands
│   │   └── stats.py             # stats/report commands
│   ├── api/
│   │   ├── __init__.py
│   │   ├── app.py               # FastAPI app
│   │   ├── routers/
│   │   │   ├── emails.py
│   │   │   ├── labels.py
│   │   │   ├── actions.py
│   │   │   ├── stats.py
│   │   │   └── query.py
│   │   ├── schemas.py           # Pydantic request/response models
│   │   └── deps.py              # FastAPI dependencies
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py            # Settings (pydantic-settings)
│   │   ├── database.py          # SQLAlchemy engine + session
│   │   └── exceptions.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── email.py             # Email ORM model
│   │   ├── label.py             # Label ORM model
│   │   ├── rule.py              # User-defined rules
│   │   ├── action_log.py        # Audit log
│   │   └── stats.py             # Stats snapshot model
│   ├── services/
│   │   ├── __init__.py
│   │   ├── gmail/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py          # OAuth2 / token management
│   │   │   ├── client.py        # Gmail API wrapper
│   │   │   └── sync.py          # Fetch + upsert pipeline
│   │   ├── ai/
│   │   │   ├── __init__.py
│   │   │   ├── provider.py      # Model provider abstraction (Ollama / OpenAI / Anthropic / Gemini)
│   │   │   ├── classifier.py    # Importance classification
│   │   │   ├── summarizer.py    # Email summarization
│   │   │   ├── embedder.py      # Vector embedding
│   │   │   └── agent.py         # Conversational AI agent
│   │   ├── vector/
│   │   │   ├── __init__.py
│   │   │   └── store.py         # ChromaDB / sqlite-vec wrapper
│   │   ├── label_engine.py      # Rule-based + AI labeling engine
│   │   ├── action_runner.py     # Batch action executor (trash/archive)
│   │   └── stats_service.py
│   └── utils/
│       ├── __init__.py
│       ├── html_parser.py       # Clean HTML email bodies
│       └── token_store.py       # Secure local token persistence
├── migrations/                  # Alembic migrations
│   └── ...
├── tests/
│   ├── unit/
│   └── integration/
├── .env.example
├── alembic.ini
├── pyproject.toml
├── README.md
└── plan.md                      # this file
```

---

## 2. Database Design

### Decision: Single SQLite Database (Primary) + ChromaDB (Vectors)

Use **SQLite** (via SQLAlchemy + Alembic) for all structured data. It's:
- Zero-config, file-based, easy to inspect
- Fast enough for tens of thousands of emails
- Portable (users can open it with DB Browser for SQLite)

Use **ChromaDB** (local persistent mode) for vector storage. It:
- Sits in a local folder alongside the SQLite file
- Has its own efficient vector index
- Supports metadata filtering (filter by date, sender, label before vector search)

When the user upgrades to a cloud model, the SQLite context (summaries, labels, classifications) is still there — no context is lost.

---

### Schema

#### `accounts` — Connected email accounts
```sql
CREATE TABLE accounts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    provider      TEXT NOT NULL DEFAULT 'gmail',       -- 'gmail' | 'outlook' (future)
    email_address TEXT NOT NULL UNIQUE,
    display_name  TEXT,
    token_path    TEXT NOT NULL,                       -- path to encrypted token file
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_synced_at DATETIME
);
```

#### `emails` — Core email store
```sql
CREATE TABLE emails (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id),
    provider_id     TEXT NOT NULL,                     -- Gmail message ID
    thread_id       TEXT,                              -- Gmail thread ID
    subject         TEXT,
    sender_name     TEXT,
    sender_email    TEXT NOT NULL,
    recipients      TEXT,                              -- JSON array
    cc              TEXT,                              -- JSON array
    received_at     DATETIME NOT NULL,
    body_text       TEXT,                              -- plain text version
    body_html       TEXT,                              -- original HTML
    snippet         TEXT,                              -- first 200 chars (from Gmail)
    has_attachments INTEGER DEFAULT 0,
    size_bytes      INTEGER,
    is_read         INTEGER DEFAULT 0,
    provider_labels TEXT,                              -- JSON array of Gmail labels
    raw_headers     TEXT,                              -- JSON for future use
    fetched_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, provider_id)
);

CREATE INDEX idx_emails_sender     ON emails(sender_email);
CREATE INDEX idx_emails_received   ON emails(received_at);
CREATE INDEX idx_emails_thread     ON emails(thread_id);
CREATE INDEX idx_emails_account    ON emails(account_id);
```

#### `email_ai_metadata` — AI-generated enrichment (1:1 with emails)
```sql
CREATE TABLE email_ai_metadata (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id            INTEGER NOT NULL UNIQUE REFERENCES emails(id) ON DELETE CASCADE,
    summary             TEXT,                          -- 2-3 sentence AI summary
    importance_label    TEXT,                          -- 'inbox' | 'archive' | 'trash' | 'review'
    importance_score    REAL,                          -- 0.0 – 1.0 confidence
    category            TEXT,                          -- 'newsletter' | 'transactional' | 'personal' | 'work' | 'promotional' | 'notification'
    action_suggestion   TEXT,                          -- Free text: "Reply by Friday", "Contains invoice"
    sentiment           TEXT,                          -- 'positive' | 'neutral' | 'negative' | 'urgent'
    topics              TEXT,                          -- JSON array of topic tags
    entities            TEXT,                          -- JSON: {people: [], companies: [], dates: []}
    embedding_id        TEXT,                          -- ChromaDB document ID
    model_used          TEXT,                          -- model that generated this
    classified_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    classification_version INTEGER DEFAULT 1
);
```

#### `labels` — System + user-defined labels
```sql
CREATE TABLE labels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,                  -- e.g. 'trash', 'archive', 'inbox', 'review', 'vip'
    label_type  TEXT NOT NULL DEFAULT 'system',        -- 'system' | 'user'
    color       TEXT,                                  -- hex for future UI
    description TEXT,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Default system labels seeded on init:
-- trash, archive, inbox, review, snooze
```

#### `email_labels` — Many-to-many: emails ↔ labels
```sql
CREATE TABLE email_labels (
    email_id    INTEGER NOT NULL REFERENCES emails(id) ON DELETE CASCADE,
    label_id    INTEGER NOT NULL REFERENCES labels(id) ON DELETE CASCADE,
    applied_by  TEXT NOT NULL DEFAULT 'ai',            -- 'ai' | 'user' | 'rule'
    applied_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (email_id, label_id)
);
```

#### `rules` — User-defined classification rules
```sql
CREATE TABLE rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    priority    INTEGER NOT NULL DEFAULT 50,           -- lower = higher priority
    is_active   INTEGER NOT NULL DEFAULT 1,
    -- Conditions (all are optional; AND logic by default)
    sender_contains     TEXT,                          -- e.g. "@amazon.com"
    subject_contains    TEXT,
    body_contains       TEXT,
    sender_not_contains TEXT,
    older_than_days     INTEGER,
    -- Action
    apply_label TEXT NOT NULL,                         -- label name to apply
    also_apply_label TEXT,                             -- optional second label
    stop_processing INTEGER DEFAULT 0,                 -- stop evaluating further rules
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

#### `action_log` — Audit trail of all actions executed
```sql
CREATE TABLE action_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id    INTEGER REFERENCES emails(id),
    action_type TEXT NOT NULL,                         -- 'trash' | 'archive' | 'label' | 'unread' | 'delete'
    source      TEXT NOT NULL DEFAULT 'cli',           -- 'cli' | 'api' | 'batch'
    dry_run     INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'pending',       -- 'pending' | 'success' | 'failed' | 'skipped'
    error_msg   TEXT,
    batch_id    TEXT,                                  -- UUID grouping batch runs
    executed_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_action_log_batch  ON action_log(batch_id);
CREATE INDEX idx_action_log_email  ON action_log(email_id);
```

#### `stats_snapshots` — Periodic stats for reporting
```sql
CREATE TABLE stats_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
    total_emails    INTEGER DEFAULT 0,
    inbox_count     INTEGER DEFAULT 0,
    archive_count   INTEGER DEFAULT 0,
    trash_count     INTEGER DEFAULT 0,
    review_count    INTEGER DEFAULT 0,
    unclassified    INTEGER DEFAULT 0,
    processed_today INTEGER DEFAULT 0,
    top_senders     TEXT,                              -- JSON array [{email, count}]
    top_categories  TEXT                               -- JSON array [{category, count}]
);
```

#### `ai_conversations` — Store conversational context for the agent
```sql
CREATE TABLE ai_conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    role        TEXT NOT NULL,                         -- 'user' | 'assistant' | 'system'
    content     TEXT NOT NULL,
    model_used  TEXT,
    token_count INTEGER,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ai_conv_session ON ai_conversations(session_id);
```

---

## 3. AI Architecture

### Provider Abstraction Layer

```
User Config
    │
    ▼
AIProvider (abstract)
    ├── OllamaProvider     → local (llama3, mistral, phi3)
    ├── OpenAIProvider     → gpt-4o-mini (cheap), gpt-4o (powerful)
    ├── AnthropicProvider  → claude-haiku (cheap), claude-sonnet
    └── GeminiProvider     → gemini-flash (cheap)
```

All providers implement the same interface:
- `classify(email) → ClassificationResult`
- `summarize(email) → str`
- `embed(text) → list[float]`
- `chat(messages, context) → str`

**Cost Strategy**: Default to local Ollama (llama3.2:3b for classify/summarize, nomic-embed-text for embeddings). Cloud models are opt-in per command or in config.

### What Gets Sent to AI

For classification/summarization, we strip HTML and truncate to ~2000 tokens:
```
From: {sender_name} <{sender_email}>
Subject: {subject}
Date: {received_at}
---
{body_text[:2000]}
```

AI responds in structured JSON:
```json
{
  "importance_label": "archive",
  "importance_score": 0.82,
  "category": "newsletter",
  "summary": "Weekly digest from TechCrunch covering AI funding rounds.",
  "action_suggestion": "No action required. Safe to archive.",
  "sentiment": "neutral",
  "topics": ["AI", "funding", "startups"],
  "entities": {
    "people": [],
    "companies": ["TechCrunch", "OpenAI"],
    "dates": []
  }
}
```

### Vector Store (ChromaDB)

Collection: `email_embeddings`
- Document: `body_text` (cleaned)
- Metadata: `{email_id, sender_email, received_at, importance_label, category}`
- Used for: semantic search ("find emails about my lease"), agent context retrieval

---

## 4. CLI Commands

Built with **Typer** (wraps Click, full type hints, auto-generates `--help`).

### Auth
```bash
mailmind auth connect                          # Start Gmail OAuth2 flow
mailmind auth connect --token ./token.json    # Use existing token file
mailmind auth status                          # Show connected accounts
mailmind auth revoke                          # Remove credentials
```

### Fetch
```bash
mailmind fetch --limit 50                     # Fetch latest 50 emails
mailmind fetch --limit 100 --since 2024-01-01
mailmind fetch --query "is:unread"            # Pass Gmail search query
mailmind fetch --no-ai                        # Fetch only, skip AI classification
```

### Classify (AI labeling)
```bash
mailmind classify --limit 100                 # Classify next 100 unclassified emails
mailmind classify --all                       # Classify everything unclassified
mailmind classify --email-id 42               # Reclassify specific email
mailmind classify --model gpt-4o-mini         # Override AI model
mailmind classify --dry-run                   # Show what would be labeled, don't save
```

### Rules
```bash
mailmind rules list
mailmind rules add --name "Amazon orders" --sender-contains "@amazon.com" --label archive
mailmind rules add --name "Boss emails" --sender-contains "boss@company.com" --label inbox --priority 1
mailmind rules delete --id 3
mailmind rules run --dry-run                  # Preview what rules would do
mailmind rules run                            # Apply rules to all unprocessed emails
```

### Actions (Batch Execution)
```bash
# Dry run — see what would happen
mailmind run trash --limit 25 --dry-run
mailmind run archive --limit 50 --dry-run
mailmind run archive --all --dry-run

# Execute
mailmind run trash --limit 25
mailmind run archive --limit 50
mailmind run archive --all
mailmind run inbox --label review             # Move 'review' labeled emails to inbox

# Replay / undo
mailmind run status --batch-id <uuid>         # Check batch job status
```

### Query (AI Agent)
```bash
mailmind ask "show me important emails from yesterday"
mailmind ask "any emails about invoices this month?"
mailmind ask "summarize my unread emails"
mailmind ask "who emailed me most this week?"
mailmind ask --session                        # Start interactive session
```

### Stats
```bash
mailmind stats                                # Overview dashboard in terminal
mailmind stats --since 7d                     # Last 7 days
mailmind stats --export stats.json
```

---

## 5. API Design (FastAPI)

All routes prefixed with `/api/v1`. Auto-generates OpenAPI docs at `/docs`.

```
GET    /api/v1/emails                    ?limit&offset&label&sender&since&until&search
GET    /api/v1/emails/{id}
GET    /api/v1/emails/{id}/summary
POST   /api/v1/emails/{id}/classify      (reclassify single email)
GET    /api/v1/emails/threads/{thread_id}

GET    /api/v1/labels
POST   /api/v1/labels
DELETE /api/v1/labels/{id}
POST   /api/v1/labels/{id}/apply         {email_ids: [...]}

GET    /api/v1/rules
POST   /api/v1/rules
PUT    /api/v1/rules/{id}
DELETE /api/v1/rules/{id}
POST   /api/v1/rules/preview             (dry run against current emails)

POST   /api/v1/actions/trash             {email_ids?: [...], label?: str, limit?: int, dry_run: bool}
POST   /api/v1/actions/archive           {email_ids?: [...], label?: str, limit?: int, dry_run: bool}
GET    /api/v1/actions/batches           (list batch jobs)
GET    /api/v1/actions/batches/{id}

GET    /api/v1/stats
GET    /api/v1/stats/senders
GET    /api/v1/stats/categories

POST   /api/v1/query                     {question: str, session_id?: str}
GET    /api/v1/query/sessions/{id}       (get conversation history)

GET    /api/v1/accounts
POST   /api/v1/accounts/connect
DELETE /api/v1/accounts/{id}

GET    /api/v1/config/models             (list available AI models)
PUT    /api/v1/config/model              {provider: str, model: str}
```

Start the API server:
```bash
mailmind serve --port 8000
# or: uvicorn mailmind.api.app:app --reload
```

---

## 6. Configuration

`~/.mailmind/config.toml` (created on first run):

```toml
[database]
path = "~/.mailmind/mailmind.db"

[vector]
provider = "chroma"                  # 'chroma' | 'sqlite-vec'
path = "~/.mailmind/chroma_db"

[ai]
default_provider = "ollama"          # 'ollama' | 'openai' | 'anthropic' | 'gemini'
default_model = "llama3.2:3b"
embedding_model = "nomic-embed-text"
max_tokens_per_email = 2000          # truncate long emails

[ai.openai]
api_key_env = "OPENAI_API_KEY"
model = "gpt-4o-mini"

[ai.anthropic]
api_key_env = "ANTHROPIC_API_KEY"
model = "claude-haiku-4-5"

[ai.ollama]
base_url = "http://localhost:11434"
model = "llama3.2:3b"

[fetch]
default_limit = 50
auto_classify = true                 # classify on fetch by default

[actions]
require_dry_run_first = true         # safety: warn if running without --dry-run first
batch_size = 20                      # Gmail API calls per batch

[api]
host = "127.0.0.1"
port = 8000
cors_origins = ["http://localhost:3000"]  # for Nuxt dev server
```

---

## 7. Importance Classification Logic

### Three-Layer System (applied in order):

**Layer 1 — User Rules** (highest priority)
- Evaluated first
- Exact match conditions: sender domain, subject keywords, etc.
- If a rule matches → apply its label, optionally stop processing

**Layer 2 — AI Classification**
- AI prompt includes: sender, subject, body snippet, user's past labeling behavior (from DB)
- Returns structured JSON with importance_label + score
- Prompt includes few-shot examples built from user's previously confirmed labels

**Layer 3 — Statistical Heuristics** (fallback / confidence boost)
- Sender history: has user replied to this sender before? → inbox
- Unsubscribe links present? → archive/trash candidate
- Subject patterns: "invoice", "receipt" → archive
- Domain reputation: known newsletter domains → archive

### Feedback Loop
Every time a user overrides an AI label (via `mailmind label --email-id 42 inbox`), this is stored and fed back into future prompts as personalization context:

```
The user previously labeled emails from newsletter@example.com as 'trash'.
The user considers emails with subject 'Invoice' as 'archive'.
```

---

## 8. Implementation Phases for Cursor Agents

### Phase 1 — Foundation (Agent Task 1)
**Prompt for Cursor:**
> "Create the Python package scaffold for mailmind. Set up pyproject.toml with dependencies (typer, sqlalchemy, alembic, pydantic-settings, python-dotenv, rich, httpx). Create the directory structure as specified in plan.md. Set up SQLAlchemy models from the schema in plan.md with Alembic migrations. Implement `core/config.py` with pydantic-settings reading from `~/.mailmind/config.toml` and environment variables. Implement `core/database.py` with session management. Add a `mailmind` CLI entry point that shows version and help."

Expected output: Runnable `mailmind --help`, migrations that create all tables.

---

### Phase 2 — Gmail Auth & Fetch (Agent Task 2)
**Prompt for Cursor:**
> "Implement Gmail OAuth2 authentication in `services/gmail/auth.py`. Use `google-auth-oauthlib` and `google-api-python-client`. Store tokens as encrypted JSON in `~/.mailmind/tokens/`. Implement `mailmind auth connect` and `mailmind auth status` CLI commands. Then implement `services/gmail/client.py` wrapping the Gmail API: `list_messages(query, max_results)`, `get_message(id)`, `trash_message(id)`, `archive_message(id)`. Implement `services/gmail/sync.py` to fetch emails and upsert into the `emails` table. Implement `mailmind fetch --limit N` CLI command with a Rich progress bar."

---

### Phase 3 — AI Provider + Classification (Agent Task 3)
**Prompt for Cursor:**
> "Implement the AI provider abstraction in `services/ai/provider.py`. Create an abstract base class `AIProvider` with methods: `classify(email_text) -> ClassificationResult`, `summarize(email_text) -> str`, `chat(messages) -> str`. Implement `OllamaProvider` using `ollama` Python SDK and `OpenAIProvider` using `openai` SDK. Use the JSON schema from plan.md for classification responses. Implement `services/ai/classifier.py` which takes an Email ORM object, builds the prompt, calls the provider, parses the response, and saves to `email_ai_metadata`. Implement `mailmind classify --limit N --dry-run` CLI command."

---

### Phase 4 — Vector Embeddings (Agent Task 4)
**Prompt for Cursor:**
> "Implement vector embeddings in `services/ai/embedder.py` using the provider's embedding endpoint. Implement `services/vector/store.py` wrapping ChromaDB in local persistent mode. Collection: `email_embeddings` with metadata fields per the schema in plan.md. After classifying an email, generate an embedding of `subject + body_text` and upsert into ChromaDB, storing the `embedding_id` in `email_ai_metadata`. Add a `mailmind embed --limit N` command to batch-generate embeddings for already-classified emails."

---

### Phase 5 — Rules Engine (Agent Task 5)
**Prompt for Cursor:**
> "Implement `services/label_engine.py` which processes an email through: (1) user-defined rules from the `rules` table in priority order, (2) AI classification if no rule matched or `importance_score < 0.7`. Implement `mailmind rules list/add/delete/run --dry-run` commands. The `run` command should apply rules to all emails in the DB that don't yet have a user-confirmed label, using Rich table output to show what would change."

---

### Phase 6 — Action Runner (Agent Task 6)
**Prompt for Cursor:**
> "Implement `services/action_runner.py`. It takes a label name (e.g. 'trash'), a limit (int or 'all'), and a `dry_run` flag. It queries emails with that label from `email_labels`, generates a `batch_id` UUID, logs each action to `action_log`, and if not dry-run, calls the Gmail API in batches of 20. Show a Rich live progress table during execution. Implement `mailmind run trash/archive --limit N --dry-run` CLI commands. After batch completes, print a summary: N succeeded, N failed, N skipped."

---

### Phase 7 — AI Agent / Query (Agent Task 7)
**Prompt for Cursor:**
> "Implement `services/ai/agent.py`. It takes a natural language question, retrieves relevant emails using ChromaDB vector search + SQLite metadata filters, builds a context-rich prompt, and calls the AI provider. Conversation history is persisted in `ai_conversations` table using a session_id. Implement `mailmind ask 'question'` and `mailmind ask --session` (interactive REPL with Rich). The agent should be able to answer questions like 'show important emails from yesterday', 'summarize unread emails', 'who emails me most?'"

---

### Phase 8 — Stats (Agent Task 8)
**Prompt for Cursor:**
> "Implement `services/stats_service.py` that computes counts by label, top senders, category breakdown, and actions taken today. Implement `mailmind stats` using a Rich layout with panels. Implement `mailmind stats --export stats.json`."

---

### Phase 9 — FastAPI (Agent Task 9)
**Prompt for Cursor:**
> "Implement the FastAPI application in `api/`. Create all routes specified in plan.md section 5. Use SQLAlchemy sessions as FastAPI dependencies. Create Pydantic schemas for all request/response models. Enable CORS for localhost:3000. Add `mailmind serve` CLI command that runs uvicorn. Ensure `/docs` shows full OpenAPI documentation with examples."

---

### Phase 10 — Tests & Polish (Agent Task 10)
**Prompt for Cursor:**
> "Write unit tests for: classifier JSON parsing, rules engine priority logic, action_runner dry_run mode, stats aggregation. Write integration tests for: fetch → classify → label → action pipeline using a mocked Gmail API. Add `--verbose` flag to all commands. Add `mailmind doctor` command that checks: Gmail connection, Ollama running, DB exists and migrated, ChromaDB accessible."

---

## 9. Key Dependencies

```toml
[project]
dependencies = [
    # CLI
    "typer[all]>=0.12",
    "rich>=13.0",

    # Database
    "sqlalchemy>=2.0",
    "alembic>=1.13",

    # Config
    "pydantic-settings>=2.0",
    "python-dotenv>=1.0",

    # Gmail
    "google-auth-oauthlib>=1.2",
    "google-auth-httplib2>=0.2",
    "google-api-python-client>=2.120",

    # AI
    "ollama>=0.2",
    "openai>=1.30",
    "anthropic>=0.25",
    "langchain-core>=0.2",        # optional: for agent orchestration

    # Vectors
    "chromadb>=0.5",
    "sentence-transformers>=3.0", # local fallback embeddings

    # API
    "fastapi>=0.111",
    "uvicorn[standard]>=0.30",

    # Utilities
    "httpx>=0.27",
    "beautifulsoup4>=4.12",       # HTML email parsing
    "python-dateutil>=2.9",
    "cryptography>=42.0",         # token encryption
]
```

---

## 10. Data Flow Summary

```
Gmail API
   │
   ▼
fetch (sync.py)
   │  upsert → emails table
   ▼
classify (classifier.py)
   │  AI → email_ai_metadata
   │  rules → email_labels
   ▼
embed (embedder.py)
   │  vectors → ChromaDB
   ▼
[User inspects stats, runs dry-run]
   │
   ▼
action_runner.py
   │  batch → Gmail API (trash/archive)
   │  log → action_log table
   ▼
stats_service.py
   │  aggregate → stats_snapshots

agent.py
   │  user question
   │  → ChromaDB similarity search
   │  → SQLite metadata filter
   │  → AI prompt with context
   │  → natural language response
   │  → save in ai_conversations
```

---

## 11. Notes for Cursor Agents

- Each Phase prompt above is designed to be a self-contained Cursor Agent task
- Always run `alembic upgrade head` after any model change
- Use `rich.console.Console` for all terminal output — never `print()`
- All Gmail API calls must handle rate limit errors with exponential backoff
- Config values should always be overridable via environment variables (e.g. `MAILMIND_AI__DEFAULT_PROVIDER=openai`)
- The `--dry-run` flag must be respected at every layer — nothing should touch Gmail unless explicitly confirmed
- Pydantic models (not dataclasses) for all AI response parsing to get validation for free