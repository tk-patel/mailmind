# MailMind — Agent Execution Plan
> This file is the single source of truth for build progress. Each new session should start by reading this file to restore context. Update the status of each phase as work is completed.

---

## How to Use This File (For Agents)

When starting a new session:
1. Read this file first
2. Find the first phase that is **not** `✅ DONE`
3. Read the phase's **Context Handoff** section for relevant state
4. Execute the phase prompt
5. Update this file: mark phase `✅ DONE`, fill in the **Result** and **Handoff Notes**

Never execute multiple phases in a single session unless they are small. One phase = one agent session.

---

## Project Overview

**MailMind** is an AI-powered email management CLI + REST API built in Python.

| Item | Value |
|------|-------|
| Language | Python 3.11+ |
| CLI Framework | Typer + Rich |
| API Framework | FastAPI |
| Database | SQLite (via SQLAlchemy + Alembic) |
| Vector DB | ChromaDB (local persistent) |
| AI Providers | Ollama (local default), OpenAI, Anthropic, Gemini |
| Package Manager | pip + pyproject.toml |
| Virtual Env | `.venv/` in project root |
| Config Location | `~/.mailmind/config.toml` |
| DB Location | `~/.mailmind/mailmind.db` |

---

## Directory Structure (Target)

```
mail-assistant/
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
│   │   ├── email.py
│   │   ├── label.py
│   │   ├── rule.py
│   │   ├── action_log.py
│   │   └── stats.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── gmail/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── client.py
│   │   │   └── sync.py
│   │   ├── ai/
│   │   │   ├── __init__.py
│   │   │   ├── provider.py
│   │   │   ├── classifier.py
│   │   │   ├── summarizer.py
│   │   │   ├── embedder.py
│   │   │   └── agent.py
│   │   ├── vector/
│   │   │   ├── __init__.py
│   │   │   └── store.py
│   │   ├── label_engine.py
│   │   ├── action_runner.py
│   │   └── stats_service.py
│   └── utils/
│       ├── __init__.py
│       ├── html_parser.py
│       └── token_store.py
├── migrations/                  # Alembic migrations
├── tests/
│   ├── unit/
│   └── integration/
├── .env.example
├── .env                         # local secrets (gitignored)
├── alembic.ini
├── pyproject.toml
├── AGENT_PLAN.md                # this file
├── plan.md                      # original design spec
└── README.md
```

---

## Phase Status Overview

| Phase | Title | Status | Session |
|-------|-------|--------|---------|
| 0 | Environment Setup | ✅ DONE | Session 0 |
| 1 | Foundation & Scaffold | ✅ DONE | Session 1 |
| 2 | Gmail Auth & Fetch | ✅ DONE | Session 2 |
| 3 | AI Provider + Classification | ✅ DONE | Session 3 |
| 4 | Vector Embeddings | ✅ DONE | Session 4 |
| 5 | Rules Engine | ✅ DONE | Session 5 |
| 6 | Action Runner | ✅ DONE | Session 6 |
| 7 | AI Agent / Query | ✅ DONE | Session 7 |
| 8 | Stats Service | ✅ DONE | Session 8 |
| 9 | FastAPI Layer | ✅ DONE | Session 9 |
| 10 | Tests & Polish | ✅ DONE | Session 10 |

Status legend: `⬜ TODO` · `🔄 IN PROGRESS` · `✅ DONE` · `❌ BLOCKED`

---

## Phase 0 — Environment Setup

**Status:** ✅ DONE

**What was done:**
- Created `pyproject.toml` with all dependencies from plan.md
- Created Python 3.11 virtual environment at `.venv/`
- Installed all packages (CLI, DB, AI, Gmail, API, utils)
- Created `.env.example` with all config keys
- Created Alembic config scaffold (`alembic.ini`)
- Created basic project directory scaffold (all `__init__.py` placeholders)
- Running `source .venv/bin/activate && mailmind --help` should work after Phase 1

**Handoff Notes for Phase 1:**
- venv is at `.venv/` — activate with `source .venv/bin/activate`
- All packages are installed; run `pip list` inside venv to verify
- The directory tree above is created but files only have stub `__init__.py`
- Phase 1 should implement: `core/config.py`, `core/database.py`, all SQLAlchemy models, Alembic migrations, and the entry point `mailmind --help`

---

## Phase 1 — Foundation & Scaffold

**Status:** ✅ DONE

**Goal:** Get `mailmind --help` working with a real SQLite DB and migrations.

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 1 of MailMind (Foundation & Scaffold):

1. `mailmind/core/config.py` — pydantic-settings class reading from `~/.mailmind/config.toml` and env vars (prefix MAILMIND_). Include database.path, vector.path, ai.default_provider, ai.default_model, ai.openai, ai.anthropic, ai.ollama settings.

2. `mailmind/core/database.py` — SQLAlchemy 2.0 async-compatible engine pointing at config's DB path. Provide `get_session()` context manager and `init_db()` to create tables.

3. `mailmind/core/exceptions.py` — custom exception classes: MailMindError, AuthError, FetchError, AIError, ConfigError.

4. `mailmind/models/` — SQLAlchemy ORM models for ALL tables in plan.md section 2:
   - accounts, emails, email_ai_metadata, labels, email_labels, rules, action_log, stats_snapshots, ai_conversations
   - All relationships and indexes as specified in plan.md

5. Alembic — run `alembic init migrations`, configure `alembic.ini` and `migrations/env.py` to use the SQLAlchemy models. Create initial migration with `alembic revision --autogenerate -m "initial"` and run `alembic upgrade head`.

6. `mailmind/cli/main.py` — Typer app with `--version` flag showing "MailMind v0.1.0". Register subcommand groups: auth, fetch, classify, rules, run, ask, stats, serve. Show a Rich welcome panel on `mailmind --help`.

7. Seed the `labels` table with default system labels: inbox, archive, trash, review, snooze.

After completing, run `mailmind --help` and `alembic current` to verify. Update AGENT_PLAN.md Phase 1 status to DONE and fill in result/handoff notes.
```

**Result:** Implemented full Phase 1 scaffold and validated baseline runtime.
- Added `core/config.py` with pydantic-settings support for `~/.mailmind/config.toml` + `MAILMIND_` env overrides (`database`, `vector`, `ai` settings).
- Added `core/database.py` with SQLAlchemy engine/session helpers (`get_session`, `init_db`) and system-label seeding.
- Added `core/exceptions.py` custom exception hierarchy.
- Implemented ORM models for all schema tables with relationships and required indexes across `models/`.
- Configured Alembic metadata wiring in `migrations/env.py`, generated initial migration `419bb646d876_initial.py`, and applied it.
- Upgraded CLI entry in `cli/main.py` with `--version`, Rich welcome panel on `--help`, registered groups (`auth`, `fetch`, `classify`, `rules`, `run`, `ask`, `stats`) and `serve`.
- Added a minimal FastAPI app scaffold at `api/app.py` so `serve` resolves immediately.

**Handoff Notes:**
- Verification completed:
  - `source .venv/bin/activate && alembic current` -> `419bb646d876 (head)`
  - `source .venv/bin/activate && mailmind --help` renders welcome panel and command list
- Migration seeds default system labels: `inbox`, `archive`, `trash`, `review`, `snooze`.
- Runtime DB path is `~/.mailmind/mailmind.db`; config defaults can be overridden with nested env vars like `MAILMIND_AI__DEFAULT_PROVIDER`.

---

## Phase 2 — Gmail Auth & Fetch

**Status:** ✅ DONE

**Goal:** Connect a Gmail account and sync emails to SQLite.

**Prerequisites:** Phase 1 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 2 of MailMind (Gmail Auth & Fetch).
Phase 1 is complete — all models, DB, and CLI scaffold exist.

1. `mailmind/utils/token_store.py` — encrypt/decrypt OAuth token JSON using `cryptography` (Fernet). Store key in `~/.mailmind/.key`. Functions: `save_token(email, token_dict)`, `load_token(email) -> dict`.

2. `mailmind/services/gmail/auth.py` — OAuth2 flow using `google-auth-oauthlib`. Scopes: `gmail.modify`, `gmail.readonly`. Save credentials to token_store. Functions: `connect_account() -> Account`, `get_credentials(email) -> Credentials`, `revoke_account(email)`.

3. `mailmind/services/gmail/client.py` — Gmail API wrapper. Build service from credentials. Methods:
   - `list_messages(query: str, max_results: int) -> list[dict]`
   - `get_message(msg_id: str) -> dict` (full format with headers + body decoded)
   - `trash_message(msg_id: str)`
   - `archive_message(msg_id: str)` (remove INBOX label)
   - All calls wrapped in exponential backoff for rate limits.

4. `mailmind/services/gmail/sync.py` — Fetch pipeline:
   - `sync_emails(account, query, limit, db_session) -> SyncResult`
   - Parse raw Gmail message dict into Email ORM fields (decode base64 body, extract headers)
   - Upsert using `(account_id, provider_id)` unique constraint
   - Return count of new/updated emails

5. `mailmind/cli/auth.py` — Typer commands: `mailmind auth connect`, `mailmind auth status`, `mailmind auth revoke`
6. `mailmind/cli/fetch.py` — `mailmind fetch --limit N --query STR --since DATE --no-ai` with Rich progress bar

After completing, test with a real Gmail account. Update AGENT_PLAN.md Phase 2 to DONE.
```

**Result:** Implemented end-to-end Gmail auth + fetch pipeline for local SQLite sync.
- Added encrypted token persistence in `mailmind/utils/token_store.py` using Fernet with key at `~/.mailmind/.key` and per-account token files in `~/.mailmind/tokens/`.
- Implemented Gmail OAuth/service auth flow in `mailmind/services/gmail/auth.py` (`connect_account`, `get_credentials`, `revoke_account`) with account upsert + token refresh handling.
- Added Gmail API wrapper in `mailmind/services/gmail/client.py` with exponential backoff and supported actions (`list_messages`, `get_message`, `trash_message`, `archive_message`).
- Built sync pipeline in `mailmind/services/gmail/sync.py` to parse Gmail payloads and upsert emails via `(account_id, provider_id)` unique key, returning `SyncResult` counts.
- Replaced CLI placeholders in `mailmind/cli/auth.py` and `mailmind/cli/fetch.py` with functional commands:
  - `mailmind auth connect|status|revoke`
  - `mailmind fetch --limit --query --since --no-ai` (with Rich progress bar)

**Handoff Notes:**
- Gmail OAuth client secret is read from `MAILMIND_GMAIL_CLIENT_SECRET_PATH`, or auto-detected as `google_client_secret.json` under project root / `mailmind/` / parent of cwd, or fallback `~/.mailmind/google_client_secret.json`.
- Use a **Desktop app** OAuth client in Google Cloud (loopback); `redirect_uri_mismatch` means the wrong client type or redirect URI is registered.
- `mailmind fetch` currently syncs the first active Gmail account and stores provider labels/headers as JSON text.
- `--no-ai` is accepted for compatibility with future phases; classification is not triggered in Phase 2.
- Session/config detail for downstream phases: `SessionLocal` uses `expire_on_commit=False` so ORM rows remain readable after `get_session()` commits.

**Start Phase 3 checklist:**
- Confirm emails exist: run `mailmind fetch --limit 20` (or similar), then inspect `emails` / `accounts` in `~/.mailmind/mailmind.db`.
- Classification prompt + JSON schema live in `plan.md` (section 3); Phase 3 prompt in this file references that section — read both before coding.

---

## Phase 3 — AI Provider + Classification

**Status:** ✅ DONE

**Goal:** Classify fetched emails using AI and store metadata.

**Prerequisites:** Phase 2 ✅ DONE, at least some emails in DB

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 3 of MailMind (AI Provider + Classification).
Phases 1 and 2 are complete.

1. `mailmind/services/ai/provider.py`:
   - Abstract base class `AIProvider` with methods: `classify(text) -> ClassificationResult`, `summarize(text) -> str`, `embed(text) -> list[float]`, `chat(messages) -> str`
   - `ClassificationResult` — Pydantic model matching the JSON schema in plan.md section 3
   - `OllamaProvider(AIProvider)` using `ollama` SDK — JSON mode for classify
   - `OpenAIProvider(AIProvider)` using `openai` SDK — structured outputs
   - `AnthropicProvider(AIProvider)` using `anthropic` SDK
   - `get_provider(config) -> AIProvider` factory function

2. `mailmind/services/ai/classifier.py`:
   - `classify_email(email: Email, provider: AIProvider, db) -> EmailAIMetadata`
   - Build prompt from plan.md section 3 format (From/Subject/Date/body truncated to 2000 tokens)
   - Parse JSON response into ClassificationResult with Pydantic validation
   - Save/update EmailAIMetadata row
   - Apply label to email_labels table

3. `mailmind/cli/label.py` — `mailmind classify --limit N --all --email-id N --model STR --dry-run`
   - Show Rich table of classification results during/after run

After completing, run `mailmind classify --limit 5 --dry-run` to verify. Update AGENT_PLAN.md Phase 3 to DONE.
```

**Result:** Implemented full AI provider abstraction layer and email classification pipeline.
- Added `LMStudioSettings` to `core/config.py` (default model: `llama3.3-8b-instruct-thinking-heretic-uncensored-claude-4.5-opus-high-reasoning-i1`).
- Created `services/ai/provider.py` with `ClassificationResult` Pydantic model, abstract `AIProvider` base class, and concrete providers: `OllamaProvider`, `OpenAIProvider`, `LMStudioProvider` (OpenAI-compatible, uses `json_schema` response format), `AnthropicProvider`.
- `get_provider(settings, override_provider, override_model)` factory function selects provider at runtime.
- Created `services/ai/classifier.py` with `classify_email()` (upserts `EmailAIMetadata`, applies label to `email_labels`), `get_unclassified_emails()`, `get_all_emails()`.
- Created `utils/html_parser.py` with `html_to_text()` and `clean_email_body()` — auto-detects HTML in `body_text` field and strips it.
- Replaced `cli/label.py` stub with full `mailmind classify` command: `--limit`, `--all`, `--email-id`, `--model`, `--provider`, `--dry-run`, `--reclassify` options; Rich progress bar + results table.
- Verified against all 20 test emails: 20/20 classified, 0 errors, rich summaries and correct labels stored in `email_ai_metadata` and `email_labels`.

**Handoff Notes:**
- Default provider is still `"ollama"` in config; use `--provider lmstudio` or set `MAILMIND_AI__DEFAULT_PROVIDER=lmstudio` to use LM Studio.
- LM Studio model default in config: `ai.lmstudio.default_model` — override via `~/.mailmind/config.toml` `[ai.lmstudio]` section or `MAILMIND_AI__LMSTUDIO__DEFAULT_MODEL`.
- Body is truncated to 1800 chars before sending to AI to stay within 4096-token model context windows.
- LM Studio uses `response_format: {type: json_schema, strict: false}` — not `json_object` (unsupported by LM Studio).
- All classification results stored in `email_ai_metadata`; labels stored in `email_labels` with `applied_by='ai'`.
- `mailmind classify --dry-run` runs AI but skips all DB writes — safe to use for testing.

**Start Phase 4 checklist:**
- All 20 emails have `email_ai_metadata` rows — run `mailmind classify --all` before starting Phase 4 to ensure embedding inputs are ready.
- Phase 4 needs the `embedding_id` column in `email_ai_metadata` to store ChromaDB doc IDs (column already exists from Phase 1 migration).

---

## Phase 4 — Vector Embeddings

**Status:** ✅ DONE

**Goal:** Embed emails into ChromaDB for semantic search.

**Prerequisites:** Phase 3 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 4 of MailMind (Vector Embeddings).

1. `mailmind/services/ai/embedder.py`:
   - `embed_text(text: str, provider: AIProvider) -> list[float]`
   - Uses provider's `embed()` method (Ollama: nomic-embed-text, OpenAI: text-embedding-3-small)
   - Truncate text to reasonable token limit before embedding

2. `mailmind/services/vector/store.py`:
   - ChromaDB client in persistent mode at config's vector.path
   - Collection: `email_embeddings`
   - `upsert_email(email_id, text, metadata: dict) -> str` — returns ChromaDB doc ID
   - `search(query_text, n_results, filters) -> list[SearchResult]`
   - `delete_email(embedding_id)`
   - Metadata fields: email_id, sender_email, received_at, importance_label, category

3. Integration: After classify_email() in classifier.py, also call embedder and store.upsert_email(), saving embedding_id to email_ai_metadata.

4. `mailmind embed --limit N` CLI command — batch embed already-classified emails that don't have an embedding_id yet

After completing, verify ChromaDB has records. Update AGENT_PLAN.md Phase 4 to DONE.
```

**Result:** Implemented complete vector embedding pipeline with ChromaDB for semantic email search.
- Created `services/ai/embedder.py` with `embed_text()` function that truncates text to 8000 chars and generates embeddings using the AI provider's `embed()` method.
- Created `services/vector/store.py` with `VectorStore` class:
  - Uses `chromadb.PersistentClient` for persistent storage at `~/.mailmind/chroma_db/`
  - Collection `email_embeddings` with cosine similarity
  - Methods: `upsert_email()`, `search()`, `delete_email()`, `count()`
  - Stores metadata: email_id, sender_email, received_at, importance_label, category
- Integrated embeddings into classification pipeline:
  - Updated `classify_email()` to accept optional `vector_store` parameter
  - Automatically generates and stores embeddings after classification (when not in dry-run mode)
  - Saves ChromaDB doc ID back to `email_ai_metadata.embedding_id`
- Created `mailmind embed` CLI command:
  - Options: `--limit N`, `--all`, `--provider`
  - Batch embeds classified emails without embeddings
  - Rich progress bar and summary statistics
  - Shows total embeddings in store after completion
- Verified functionality:
  - Successfully embedded 20 test emails
  - Vector search returns relevant results ordered by cosine distance
  - ChromaDB persistence works correctly across sessions

**Handoff Notes:**
- ChromaDB storage location: `~/.mailmind/chroma_db/` (configurable via `vector.path` in config)
- Embedding models by provider:
  - Ollama: `nomic-embed-text`
  - OpenAI: `text-embedding-3-small`
  - LM Studio: `text-embedding-nomic-embed-text-v1.5`
  - Anthropic: Not supported (raises `NotImplementedError`)
- Text is truncated to 8000 chars before embedding to stay within token limits
- Embeddings are stored with subject + body combined (subject first, then double newline, then body)
- `mailmind classify` now automatically generates embeddings unless `--dry-run` is used
- `mailmind embed` processes only emails that have AI metadata but no embedding_id yet
- Vector search uses cosine similarity (lower distance = more similar)
- The `SearchResult` dataclass includes: email_id, distance, sender_email, received_at, importance_label, category

**Start Phase 5 checklist:**
- Phase 7 (AI Agent / Query) will use the vector store for semantic search queries like "show me important emails from yesterday"
- Vector search can be filtered by metadata (e.g., category="work", importance_label="inbox")
- All 20 test emails are embedded and searchable

---

## Phase 5 — Rules Engine

**Status:** ✅ DONE

**Goal:** Let users define rules that label emails automatically.

**Prerequisites:** Phase 3 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 5 of MailMind (Rules Engine).

1. `mailmind/services/label_engine.py`:
   - `apply_rules(email: Email, db) -> RuleMatch | None` — evaluates rules in priority order, returns first match
   - Rule conditions: sender_contains, subject_contains, body_contains, sender_not_contains, older_than_days
   - After rule match, apply label to email_labels with applied_by='rule'
   - `process_email(email, provider, db)` — Layer 1 (rules) → Layer 2 (AI) → Layer 3 (heuristics)
   - Heuristics: unsubscribe link → archive/trash candidate, known newsletter domains, invoice/receipt subjects

2. `mailmind/cli/` rules commands:
   - `mailmind rules list` — Rich table of all rules
   - `mailmind rules add --name STR --sender-contains STR --subject-contains STR --label STR --priority N`
   - `mailmind rules delete --id N`
   - `mailmind rules run --dry-run` — apply rules to unlabeled emails, show preview table

After completing, add a test rule and run `mailmind rules run --dry-run`. Update AGENT_PLAN.md Phase 5 to DONE.
```

**Result:** Implemented Phase 5 rule matching, layered `process_email()`, and full `mailmind rules` CLI.
- Added `mailmind/services/label_engine.py`:
  - **`apply_rules()`** — active rules sorted by `priority` ascending (lower runs first), stable `id` tie‑break; optional conditions use AND logic; degenerate rules with no conditions are ignored; `older_than_days` matches messages **older than** that many days.
  - **`apply_heuristics()`** — deterministic labels with `applied_by='heuristic'` (unsubscribe/opt-out, newsletter-ish senders, invoice/receipt-ish subjects); skips aggressive `archive` when `inbox`/`review` already present.
  - **`process_email()`** — rules → optional AI (skipped when a rule matches unless `skip_ai_if_rule_matched=False`) → heuristics; **`get_emails_without_labels()`** for emails with no rows in `email_labels`.
- Wired `mailmind/cli/action.py` — **`rules list | add | delete | run`** (`--dry-run`, `--limit`, `--all`, optional `--with-ai` for full pipeline with embeddings when not dry‑run).

**Handoff Notes:**
- **Default `rules run`** only targets emails that have **no** `email_labels` rows (true “MailMind-unlabeled”). After `classify`, most mail will have labels — use **`mailmind rules run --dry-run --all [--limit N]`** to preview rules against stored mail without wiping DB.
- Add extra conditions on `rules add` via `--body-contains`, `--sender-not-contains`, `--older-than-days`, `--also-label`.
- Phase 6 can call `process_email` or extend `run` for batch actions.

**Start Phase 6 checklist:**
- Confirm `rules run` (non–dry-run) behavior with a throwaway rule + `mailmind rules list`, or inspect `email_labels.applied_by='rule'` in SQLite.
- Action runner will need emails selected by label (`email_labels`) and Gmail client for mutations.

---

## Phase 6 — Action Runner

**Status:** ✅ DONE

**Goal:** Execute batch Gmail actions (trash/archive) with audit trail.

**Prerequisites:** Phases 2, 3, 5 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 6 of MailMind (Action Runner).

1. `mailmind/services/action_runner.py`:
   - `run_action(action: str, label: str, limit: int | str, dry_run: bool, db, gmail_client) -> BatchResult`
   - Generates a UUID batch_id
   - Queries emails by label from email_labels
   - Logs each email to action_log with status='pending'
   - If not dry_run: calls gmail_client.trash_message() or archive_message() in batches of 20
   - Updates action_log status to 'success'/'failed'
   - Returns BatchResult with counts

2. CLI commands (in `mailmind/cli/action.py`):
   - `mailmind run trash --limit N --dry-run`
   - `mailmind run archive --limit N --all --dry-run`
   - `mailmind run status --batch-id UUID`
   - Rich live progress table during execution
   - Print summary: N succeeded, N failed, N skipped

After completing, run `mailmind run trash --limit 5 --dry-run`. Update AGENT_PLAN.md Phase 6 to DONE.
```

**Result:** Implemented batch action runner with SQLite audit trail and `mailmind run` CLI.
- Added `mailmind/services/action_runner.py`: `run_action()` generates a UUID `batch_id`, selects emails via `email_labels` + `labels.name`, inserts `action_log` rows (`pending` → `skipped` in dry-run, else Gmail `trash`/`archive` with chunks of 20 API calls), per-account `GmailClient` via `get_credentials`, optional `on_step` hook for live UI; returns `BatchResult` (succeeded/failed/skipped).
- Extended `mailmind/cli/action.py`: `mailmind run trash|archive` with `--limit` / `--all`, `--label` (defaults `trash` / `archive`), `--dry-run`; Rich `Live` table during execution; summary line with counts and `batch_id`; `mailmind run status --batch-id` lists batch rows with subject and optional inline error text.

**Handoff Notes:**
- Dry-run rows end as `status=skipped` with `dry_run=1`; live Gmail runs use `success` / `failed` + `error_msg`.
- **`--all`** means no SQL limit (all emails with that label); if both `--limit` and `--all` are passed, **`--all` wins** (unlimited).
- Default labels: **trash** → `--label trash`; **archive** → `--label archive`. Override with `--label review` (etc.) when needed.
- Writes go to `~/.mailmind/mailmind.db`; sandboxed environments that cannot write there will raise SQLite readonly errors — run with a writable MailMind home.
- Multi-account: one Gmail client per `Account` resolved from each email’s `account_id`.

**Start Phase 7 checklist:**
- After a dry-run, copy `batch_id` and run `mailmind run status --batch-id …` to inspect `action_log`.
- For a live Gmail test, use a **non–dry-run** on a throwaway label + `--limit 1` once satisfied credentials work.

---

## Phase 7 — AI Agent / Query

**Status:** ✅ DONE

**Goal:** Natural language queries over email data.

**Prerequisites:** Phase 4 ✅ DONE (embeddings), Phase 3 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 7 of MailMind (AI Agent / Query).

1. `mailmind/services/ai/agent.py`:
   - `answer_question(question: str, session_id: str, provider: AIProvider, vector_store, db) -> str`
   - Generates embeddings for the question
   - Retrieves top-K relevant emails from ChromaDB
   - Fetches full email details from SQLite
   - Builds context-rich prompt with email data + conversation history
   - Calls provider.chat()
   - Saves user question + assistant answer to ai_conversations table
   - Returns natural language response

2. CLI commands (`mailmind/cli/query.py`):
   - `mailmind ask "question"` — single question, print response
   - `mailmind ask --session` — interactive REPL with prompt_toolkit or Rich, maintains session_id across turns
   - Handle questions: "show me important emails from yesterday", "summarize unread emails", "who emails me most?"

After completing, run `mailmind ask "what are my most recent emails?"`. Update AGENT_PLAN.md Phase 7 to DONE.
```

**Result:** Implemented full RAG-based AI agent and natural language query CLI.
- Created `mailmind/services/ai/agent.py`:
  - `answer_question(question, session_id, provider, vector_store, db, top_k, model_name) -> str` — full RAG pipeline: embed question → ChromaDB search → fetch Email + EmailAIMetadata from SQLite → build context prompt with history → call `provider.chat()` → persist Q&A to `ai_conversations`.
  - `get_conversation_history(session_id, db, max_turns)` — loads prior turns for multi-turn sessions.
  - `new_session_id()` — generates a UUID session ID.
  - `_format_email_context()` — compact block formatter for each retrieved email.
  - Gracefully handles providers without embedding support (e.g. Anthropic) by skipping vector search.
- Rewrote `mailmind/cli/query.py` with a callback-based Typer app (`invoke_without_command=True`):
  - `mailmind ask "question"` — single-shot answer with Rich Markdown panel output.
  - `mailmind ask --session` — interactive REPL with Rich `Prompt`, persists conversation across turns.
  - Options: `--provider`, `--model`, `--top-k` (default 8).
- Verified CLI help renders correctly.

**Handoff Notes:**
- The `ask` command uses vector search to find top-K relevant emails; if no embeddings exist (`mailmind embed` not yet run), it falls back gracefully and answers without context.
- Conversation history is stored in `ai_conversations` with `session_id`; each turn is `role=user` + `role=assistant`.
- Interactive session maintains `session_id` across REPL turns so the model retains conversation context.
- The context prompt is injected as part of the user message (not system message) to stay compatible with all providers.
- Provider without embedding support (Anthropic) will answer without vector context — no crash.

**Start Phase 8 checklist:**
- Run `mailmind ask "summarize my inbox"` to verify end-to-end before starting Phase 8.
- Phase 8 (`stats_service.py`) has no dependencies on Phase 7 — can start immediately.

---

## Phase 8 — Stats Service

**Status:** ✅ DONE

**Goal:** Dashboard showing email counts, categories, top senders.

**Prerequisites:** Phases 1–3 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 8 of MailMind (Stats Service).

1. `mailmind/services/stats_service.py`:
   - `compute_stats(db, since: datetime | None) -> StatsSnapshot`
   - Counts: total, by label (inbox/archive/trash/review), unclassified, processed today
   - Top 10 senders by email count
   - Category breakdown (newsletter/work/personal/etc.)
   - Saves snapshot to stats_snapshots table

2. `mailmind/cli/stats.py`:
   - `mailmind stats` — Rich layout with panels: Overview, Top Senders, Categories, Recent Actions
   - `mailmind stats --since 7d` — filter by time window
   - `mailmind stats --export stats.json` — write JSON to file

After completing, run `mailmind stats`. Update AGENT_PLAN.md Phase 8 to DONE.
```

**Result:** Implemented `mailmind/services/stats_service.py` and wired `mailmind stats` CLI.
- **`compute_stats()`** — Filters emails by `received_at >= since` when `since` is set; counts totals; per-label counts via `email_labels` + system labels `inbox`/`archive`/`trash`/`review`; **unclassified** = no `email_ai_metadata` row; **processed today** = rows classified today (`classified_at >= start of local calendar day`), scoped by the same `received_at` filter when `--since` is used; top 10 senders by `sender_email`; category breakdown from `email_ai_metadata.category`; persists JSON lists on `StatsSnapshot.top_senders` / `top_categories` and **inserts** a row into `stats_snapshots` each run.
- **`fetch_recent_actions()`** — Last 15 `action_log` rows with subject from joined `emails`, for the Recent Actions panel.
- **`snapshot_payload()`** — Structured dict for `--export` (includes parsed sender/category lists).
- **`mailmind/cli/stats.py`** — Default command (no subcommand): Overview panel; side-by-side Top senders / Categories; Recent actions table; **`--since`** accepts `Nd`, `Nh`, `Nw`, or `YYYY-MM-DD` (start of that day); **`--export PATH`** writes JSON with `since_received_at_cutoff` + `snapshot`.

**Handoff Notes:**
- Each `mailmind stats` run **writes** to SQLite (`stats_snapshots`) — the MailMind DB directory must be writable (same constraint as other commands).
- **`--since`** applies to **`received_at`** for counts, senders, and categories; **Recent actions** is always global (latest audit rows), not filtered by `--since`.
- Phase 9 (`GET /stats`) can reuse `compute_stats` / `snapshot_payload` patterns.

**How to test Phase 8 (manual):**
1. `source .venv/bin/activate`
2. Ensure the MailMind DB exists and is migrated (`alembic upgrade head`) and ideally has fetched/classified mail (`mailmind fetch`, `mailmind classify`) so counts are non-trivial.
3. `mailmind stats` — expect Overview, Top senders (up to 10), Categories, Recent actions; confirm a new row appears in `stats_snapshots` (e.g. `sqlite3 ~/.mailmind/mailmind.db 'SELECT id,total_emails,snapshot_at FROM stats_snapshots ORDER BY id DESC LIMIT 3;'`).
4. `mailmind stats --since 7d` — same layout; Overview shows the resolved cutoff timestamp; numbers reflect only emails with `received_at` on or after that cutoff.
5. `mailmind stats --export /tmp/stats.json` — creates JSON; open the file and verify `snapshot.total_emails`, `snapshot.top_senders`, `snapshot.top_categories` match the on-screen summary.
6. `mailmind stats --help` — documents `--since` and `--export`.

---

## Phase 9 — FastAPI Layer

**Status:** ✅ DONE

**Goal:** REST API exposing all features for future web UI.

**Prerequisites:** Phases 1–8 ✅ DONE

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 9 of MailMind (FastAPI Layer).

1. `mailmind/api/app.py` — FastAPI app with CORS, lifespan (DB init on startup), include all routers
2. `mailmind/api/schemas.py` — Pydantic models for all request/response bodies
3. `mailmind/api/deps.py` — FastAPI dependencies: get_db(), get_provider(), get_vector_store()
4. Implement all routers per plan.md section 5:
   - `api/routers/emails.py` — GET /emails, GET /emails/{id}, GET /emails/{id}/summary, POST /emails/{id}/classify
   - `api/routers/labels.py` — CRUD + apply
   - `api/routers/actions.py` — trash/archive batch, batch status
   - `api/routers/stats.py` — stats + senders + categories
   - `api/routers/query.py` — POST /query, GET /query/sessions/{id}
5. `mailmind/cli/main.py` — add `mailmind serve --port N` command running uvicorn

After completing, run `mailmind serve` and verify `/docs` shows all routes. Update AGENT_PLAN.md Phase 9 to DONE.
```

**Result:** Implemented full FastAPI REST API layer with 32 routes across 8 routers.
- Created `mailmind/api/deps.py` — `get_db()`, `get_provider_dep()`, `get_vector_store_dep()` FastAPI dependency functions.
- Created `mailmind/api/schemas.py` — Full set of Pydantic request/response models for all endpoints (accounts, emails, labels, rules, actions, stats, query, config).
- Created `mailmind/api/routers/` package with 8 router modules:
  - `emails.py` — `GET /emails` (paginated + filtered), `GET /emails/{id}`, `GET /emails/{id}/summary`, `POST /emails/{id}/classify`, `GET /emails/threads/{thread_id}`
  - `labels.py` — `GET /labels`, `POST /labels`, `DELETE /labels/{id}`, `POST /labels/{id}/apply`
  - `rules.py` — `GET /rules`, `POST /rules`, `PUT /rules/{id}`, `DELETE /rules/{id}`, `POST /rules/preview`
  - `actions.py` — `POST /actions/trash`, `POST /actions/archive`, `GET /actions/batches`, `GET /actions/batches/{id}`
  - `stats.py` — `GET /stats`, `GET /stats/senders`, `GET /stats/categories`
  - `query.py` — `POST /query`, `GET /query/sessions/{id}`
  - `accounts.py` — `GET /accounts`, `GET /accounts/{id}`, `DELETE /accounts/{id}`
  - `config.py` — `GET /config/models`, `PUT /config/model`
- Updated `mailmind/api/app.py` — CORS middleware (localhost:3000/5173), `lifespan` DB init, all routers included under `/api/v1`.
- `mailmind serve --port N` was already present from Phase 1 scaffold; now fully functional.
- Created `API_DOCS.md` — Comprehensive API documentation for dashboard developers covering all endpoints, request/response shapes, TypeScript examples, and environment variables.

**Handoff Notes:**
- Start server: `mailmind serve` (default port 8000) or `uvicorn mailmind.api.app:app --reload`
- Swagger UI: `http://127.0.0.1:8000/docs`
- All routes verified via `python -c "from mailmind.api.app import app; ..."` — 32 routes load cleanly, no linter errors.
- `POST /actions/trash` and `POST /actions/archive` have `dry_run: true` as default — safe by default.
- `POST /query` creates a new `session_id` if not provided; pass it back for multi-turn conversations.
- AI provider and model can be overridden per-request in `/classify` and `/query` endpoints.
- CORS is pre-configured for `localhost:3000` and `localhost:5173`.

**How to test Phase 9 (manual):**
1. `source .venv/bin/activate && mailmind serve`
2. Open `http://127.0.0.1:8000/docs` — all 32 routes should be visible in Swagger UI.
3. `GET /api/v1/emails` — returns paginated email list.
4. `GET /api/v1/stats` — returns dashboard stats snapshot.
5. `POST /api/v1/query` with `{"question": "What are my most recent emails?"}` — returns AI answer.
6. `POST /api/v1/actions/trash` with `{"dry_run": true}` — returns batch preview (no Gmail calls).

---

## Phase 10 — Tests & Polish

**Status:** ✅ DONE

**Goal:** Tests, `mailmind doctor`, and `--verbose` flags throughout.

**Agent Prompt:**
```
Read AGENT_PLAN.md first for context.

Implement Phase 10 of MailMind (Tests & Polish).

1. Unit tests (`tests/unit/`):
   - `test_classifier.py` — JSON parsing edge cases, Pydantic validation
   - `test_rules_engine.py` — priority logic, condition matching, stop_processing flag
   - `test_action_runner.py` — dry_run mode doesn't call Gmail, batch logging
   - `test_stats_service.py` — aggregation correctness

2. Integration tests (`tests/integration/`):
   - `test_pipeline.py` — fetch → classify → label → action using mocked Gmail API
   - Use pytest fixtures for in-memory SQLite DB

3. `mailmind doctor` command:
   - Check Gmail credentials exist and are valid
   - Check Ollama is running at configured URL
   - Check DB exists and is migrated (alembic current == head)
   - Check ChromaDB path is accessible
   - Print Rich table: ✅/❌ for each check

4. Add `--verbose` flag to all commands that prints debug info (SQL queries, API calls, token counts)

After completing, run `pytest tests/` and `mailmind doctor`. Update AGENT_PLAN.md Phase 10 to DONE.
```

**Result:** Completed Phase 10 deliverables.
- **`mailmind/core/verbose.py`** — global CLI verbose flag plus `approx_token_count()` for debug lines.
- **`mailmind doctor`** (`mailmind.cli.doctor.run_doctor`) — Rich table checks: SQLite path, Alembic revision vs head (via repo `alembic.ini`), Chroma directory writable, `GET /api/tags` against configured Ollama base URL, Gmail `users.getProfile` for each active account using stored OAuth tokens. Registered as top-level `mailmind doctor` in `cli/main.py`.
- **`--verbose`** on the root Typer callback (`mailmind --verbose …`) — enables SQLAlchemy `engine.echo`, Gmail client operation lines (stderr), AI provider classify/embed/chat approximate token diagnostics, `sync_emails` listing summary, `embed_text`, and `answer_question` RAG prompt sizing (stderr via Rich).
- **`database.set_sql_echo()`** toggles SQL echo on the shared engine for verbose sessions.
- **`process_email`** now respects **`stop_processing`**: AI is suppressed when `skip_ai_if_rule_matched` is true *or* when the matched rule has `stop_processing` set (even if `skip_ai_if_rule_matched` is false).
- **Tests:** `tests/conftest.py` in-memory SQLite + system labels; unit tests for classifier JSON/`ClassificationResult`, rules engine (priority, AND conditions, stop_processing + AI skip, `older_than_days`), action runner dry-run vs live Gmail mock, stats aggregates; integration test simulates synced email → dry-run classify → rule evaluation.

**Handoff Notes:**
- Integration test intentionally **simulates fetch** by inserting an `Email` row (avoids constructing real `googleapiclient` Gmail clients in CI).
- **`mailmind doctor`** exits with code **1** if any check fails; Gmail/Ollama failures are expected when offline or not configured.
- Verbose SQL appears on **stderr** via SQLAlchemy echo; combine with `mailmind --verbose classify …` etc.

**How to test Phase 10 (manual):**
1. `source .venv/bin/activate && pip install -e ".[dev]"` — pytest + tooling.
2. `pytest tests/ -v` — all unit + integration tests should pass (13 tests).
3. `mailmind doctor` — expect a Rich table; Gmail/Ollama rows may show FAIL without credentials or local Ollama; SQLite/Chroma/Alembic should PASS when run from the repo with migrations applied (`alembic upgrade head`).
4. `mailmind --verbose classify --limit 1 --dry-run` — stderr shows SQL echo plus `[dim]…[/]` lines for classify token estimates (requires AI provider reachable if not mocked).
5. `mailmind --help` — documents `--verbose` on the root command.

---


## Key Conventions (Read Before Every Session)

- **Always activate venv:** `source .venv/bin/activate` before running any Python commands
- **Never use `print()`** — use `rich.console.Console` for all output
- **Dry-run is sacred** — no Gmail API mutations without `dry_run=False` explicitly
- **Exponential backoff** on all Gmail API calls
- **Pydantic for AI responses** — never parse JSON manually
- **Run migrations after model changes:** `alembic upgrade head`
- **Config overridable via env vars:** prefix `MAILMIND_` (e.g. `MAILMIND_AI__DEFAULT_PROVIDER=openai`)
- **DB location:** `~/.mailmind/mailmind.db` (created on first run)
- **Vector DB location:** `~/.mailmind/chroma_db/`
- **Token storage:** `~/.mailmind/tokens/` (encrypted with Fernet)

---

## Environment Quick Reference

```bash
# Activate venv
source .venv/bin/activate

# Run CLI
mailmind --help

# Run migrations
alembic upgrade head

# Run API server
mailmind serve --port 8000

# Run diagnostics
mailmind doctor

# Run tests
pytest tests/ -v

# Check current DB schema version
alembic current
```
