# MailMind

**MailMind** is an AI-powered email assistant that syncs Gmail into a local SQLite database, classifies mail with pluggable LLM backends, stores semantic embeddings in ChromaDB, applies rules and heuristics, runs batch Gmail actions with an audit trail, and answers natural-language questions over your mail. It ships as a **Typer/Rich CLI** and a **FastAPI REST API** intended for local use and future dashboards.

---

## What it does

| Capability | Description |
|------------|-------------|
| **Gmail sync** | OAuth2 (desktop flow), fetch messages into SQLite, encrypted token storage |
| **AI classification** | Summaries, importance labels, categories, sentiment; CLI classify skips already-done mail unless `--reclassify`, then chains embeddings + rules by default |
| **Vector search** | Email embeddings in ChromaDB for semantic retrieval |
| **Rules engine** | Priority-ordered rules (sender/subject/body/age conditions) plus heuristics; layered with optional AI |
| **Batch actions** | Trash/archive in Gmail driven by MailMind labels, with SQLite `action_log` batches |
| **Ask / RAG** | Natural-language Q&A using retrieved email context and conversation history |
| **Statistics** | Dashboard-style counts, top senders, categories, recent actions; snapshots persisted |
| **REST API** | Same features exposed under `/api/v1` for UI clients |

For build status, phase notes, and agent handoffs, see [AGENT_PLAN.md](AGENT_PLAN.md). The original design spec lives in [plan.md](plan.md).

---

## Stack

| Area | Choice |
|------|--------|
| Language | Python 3.11+ |
| CLI | Typer + Rich |
| API | FastAPI + Uvicorn |
| Database | SQLite (SQLAlchemy 2.x, Alembic migrations) |
| Vectors | ChromaDB (persistent local directory) |
| AI | Ollama, OpenAI-compatible (LM Studio), OpenAI, Anthropic (embedding support varies by provider) |
| Gmail | `google-auth-oauthlib`, Gmail API with backoff |

---

## Installation

```bash
cd mail-assistant
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"    # omit [dev] if you skip tests/lint tools
```

Apply database migrations from the repo root:

```bash
alembic upgrade head
```

---

## Configuration

- **User config:** `~/.mailmind/config.toml` (optional; pydantic-settings).
- **Environment:** variables prefixed with `MAILMIND_` override config. Copy [.env.example](.env.example) to `.env` in the project root. Load order is documented in `.env.example` (`~/.mailmind/.env` then project `.env`).

Important paths (defaults):

| Path | Purpose |
|------|---------|
| `~/.mailmind/mailmind.db` | SQLite database |
| `~/.mailmind/chroma_db/` | ChromaDB persistence |
| `~/.mailmind/tokens/` | Encrypted Gmail OAuth tokens |
| `~/.mailmind/.key` | Fernet key for token encryption |

**Gmail:** Create a **Desktop app** OAuth 2.0 client in Google Cloud Console, download the client secret JSON, and point `MAILMIND_GMAIL__CLIENT_SECRET_PATH` at it (see `.env.example`).

**AI:** Set `MAILMIND_AI__DEFAULT_PROVIDER` and `MAILMIND_AI__DEFAULT_MODEL` to match your stack (e.g. Ollama, LM Studio, OpenAI).

---

## CLI reference

Global options (root command):

- `mailmind --version` / `-v` — print version  
- `mailmind --help` / `-h` — help with welcome panel  
- `mailmind --verbose` — SQL echo, Gmail/AI debug hints (stderr)

### `mailmind doctor`

Health checks: SQLite, Alembic head, Chroma path, Ollama reachability, Gmail token/profile per active account. Exits `1` if any check fails.

### `mailmind auth`

| Command | Purpose |
|---------|---------|
| `mailmind auth connect` | Run OAuth and store account + encrypted token |
| `mailmind auth status` | Show connected accounts |
| `mailmind auth revoke` | Disconnect / revoke |

### `mailmind fetch`

Syncs the first active Gmail account into the local DB using Gmail’s search syntax under the hood. **Already imported messages are skipped**: MailMind compares each Gmail message ID to `emails.provider_id` before calling **`messages.get`**, so repeat runs mainly cost **`messages.list`** pagination (until every query result has been scanned or enough new inserts are queued). Rows are inserted only once here; fetch **does not** refresh metadata for mail already stored (use future tooling if we add a `--refresh`-style workflow).

| Flag | Purpose |
|------|---------|
| `--limit` / `-n` | Maximum **new** emails to ingest this run (**IDs already in the DB are skipped** toward that cap — MailMind keeps listing/paging Gmail until enough unseen IDs appear or Gmail runs out). If omitted, every matching Gmail ref not yet locally stored is downloaded (pagination can still be heavy on large searches). |
| `--query` | Extra raw Gmail `q` string (combined with the other filters below). |
| `--since YYYY-MM-DD` | Adds `after:YYYY/MM/DD` (received on or after this date). |
| `--from` / `-f` | Restrict to a sender address (`from:` in Gmail). |
| `--unread` / `-u` | Only unread mail (`is:unread`). |
| `--keyword` / `-k` | Word or phrase matched by Gmail search (subject/body/snippet). **Repeat** the flag for multiple terms (combined as Gmail AND). Phrases with spaces are quoted automatically. |
| `--no-ai` | Reserved / no post-fetch AI in the current pipeline. |

Successful runs print **`new=`**, **`skipped=`** (refs that were already synced), and **`processed=`** (new inserts this run).

**Classification guard:** **`mailmind fetch`** exits **`1`** if any **`classification_jobs`** row is **`pending`** or **`running`** (foreground classify or the default background worker). Waiting avoids SQLite contention and **`database is locked`** errors. Inspect jobs with **`mailmind classification-jobs list`** until the worker finishes (status **`completed`** or **`failed`**), then retry fetch.

**Examples**

```bash
# Up to 100 new messages from billing@example.com since New Year’s Day (already-imported skipped)
mailmind fetch --from billing@example.com --since 2026-01-01 --limit 100

# All unread mail from a colleague not yet synced (scan may still walk many Gmail list pages if the mailbox is busy)
mailmind fetch --from colleague@company.com --unread

# Keyword search: invoices mentioning “Q1” (two AND terms)
mailmind fetch -k invoice -k Q1 --limit 50

# Raw Gmail query plus filters (combined with spaces)
mailmind fetch --query "has:attachment" --since 2026-04-01 --limit 25
```

Running **`mailmind fetch` with no filters and no `--limit`** matches an empty Gmail query (typically whole-mailbox breadth). You’ll see a warning first; prefer `--since`, `--limit`, `--unread`, or `--from` when you intend a narrower crawl.

### `mailmind classify`

Runs the AI classifier on mail **without** `email_ai_metadata`. Messages that are **already classified** are skipped so you do not waste model tokens—unless you pass **`--reclassify`**.

| Flag | Purpose |
|------|---------|
| `--limit N` / `-n` | Maximum eligible emails to process per run (default **10**). |
| `--all` | Process **every** eligible email (newest first); ignores `--limit`. Without `--reclassify`, “eligible” means **unclassified only**. |
| `--email-id ID` | Classify a single message by database ID (always invokes the model for that row). |
| `--reclassify` | Expand the pool to **include mail that already has AI metadata** so you can re-run the model (combine with `--limit` or `--all`). |
| `--dry-run` | Run the model but **do not** persist anything (embed/rules chain skipped). |
| `--classify-only` | Save classification **only** — **skip** vector embeddings and the rule pass after classify (useful to defer embedding calls). |
| `--foreground` / `-F` | Run **blocking** in this terminal. **Default:** enqueue a **background** worker subprocess so you can keep using the shell; progress is stored in SQLite (`classification_jobs`). |
| `--model` / `--provider` | Override AI backend for this run. |

Each classify invocation creates a **`classification_jobs`** row (`pending` → `running` → `completed` or `failed`) with counters (`emails_processed`, `embeddings_created`, `rule_matches`, …). Use **`mailmind classification-jobs`** to inspect runs.

**Pipeline (default):** after classification succeeds (unless `--dry-run` or `--classify-only`), MailMind **embeds** successes that still lack `embedding_id`, then **`apply_rules`** on those emails. Standalone **`mailmind embed`** remains available to backfill embeddings.

### `mailmind classification-jobs`

| Command | Purpose |
|---------|---------|
| `mailmind classification-jobs list` | Recent jobs (default limit 20), showing id, status, source, progress `processed/total`, created time. |
| `mailmind classification-jobs show ID` | Full snapshot for polling dashboards or debugging failed jobs (`error_message`, per-phase counts). |

Background workers run as **`python -m mailmind.classification_job_worker <job_id>`** (spawned automatically). SQLite uses **WAL** mode so the API can read live progress while a job runs.

### `mailmind embed`

Backfill embeddings for classified mail missing `embedding_id`.

- `--limit N` / `--all`  
- `--provider` — embedding-capable provider (Ollama, OpenAI, LM Studio; not Anthropic)

### `mailmind rules`

| Command | Purpose |
|---------|---------|
| `mailmind rules list` | Show rules (priority ascending) |
| `mailmind rules add` | Add rule: `--name`, `--label`, `--priority`, plus conditions (`--sender-contains`, `--subject-contains`, `--body-contains`, `--sender-not-contains`, `--older-than-days`, `--also-label`) |
| `mailmind rules delete --id N` | Remove a rule |
| `mailmind rules run` | Apply rules (`--dry-run`, `--limit`, `--all`, `--with-ai` + optional `--provider` / `--model`) |

Default `rules run` targets mail with **no** MailMind labels; use `--all` to evaluate stored mail broadly.

### `mailmind run`

Batch Gmail mutations by MailMind label; logs to `action_log` with a `batch_id`.

| Command | Purpose |
|---------|---------|
| `mailmind run trash` | Trash messages (default label: `trash`) |
| `mailmind run archive` | Archive (default label: `archive`) |
| `mailmind run status --batch-id UUID` | Inspect a batch |

Options: `--limit` / `--all`, `--label`, `--dry-run`. Prefer dry runs before live runs.

### `mailmind ask`

RAG-style Q&A over email (vector retrieval + SQLite context + optional chat history).

- `mailmind ask "your question"` — one-shot  
- `mailmind ask --session` — multi-turn REPL  
- `--provider` / `--model` / `--top-k` — retrieval and model overrides  

### `mailmind stats`

Rich dashboard: overview, top senders, categories, recent actions.

- `--since` — e.g. `7d`, `24h`, `2w`, or `YYYY-MM-DD` (filters by `received_at`)  
- `--export path.json` — write snapshot JSON  

### `mailmind serve`

Starts the FastAPI app on `127.0.0.1` (default port **8000**).

```bash
mailmind serve --port 8000
```

Equivalent: `uvicorn mailmind.api.app:app --reload --port 8000` for development.

---

## REST API

**Full reference:** [API_DOCS.md](API_DOCS.md) — base URL `http://127.0.0.1:8000/api/v1`, Swagger UI at `http://127.0.0.1:8000/docs`, ReDoc at `http://127.0.0.1:8000/redoc`.

The API is aimed at **local** use (`127.0.0.1`); there is no token auth in the default setup. CORS allows common local front-end dev ports.

Summary of route groups:

| Area | Endpoints (prefix `/api/v1`) |
|------|-------------------------------|
| Health | `GET /health` |
| Accounts | `GET/DELETE /accounts`, `GET /accounts/{id}` |
| Emails | list/filter, `GET /emails/{id}`, summary, classify, threads |
| Labels | CRUD + apply |
| Rules | CRUD + preview |
| Actions | trash/archive batches, batch listing and detail |
| Stats | aggregate stats, senders, categories |
| Query | `POST /query`, session history |
| Classification jobs | `POST /classification-jobs`, `GET /classification-jobs`, `GET /classification-jobs/{id}` |

Details, request bodies, and examples are in [API_DOCS.md](API_DOCS.md).

---

## Repository layout

```
mail-assistant/
├── mailmind/
│   ├── cli/           # Typer commands (auth, fetch, classify, classification-jobs, embed, …)
│   ├── api/           # FastAPI app, routers, schemas, dependencies
│   ├── core/          # config, database, exceptions, verbose helpers
│   ├── models/        # SQLAlchemy ORM
│   └── services/      # Gmail, AI, vector store, rules, actions, stats, agent
├── migrations/        # Alembic
├── tests/
├── pyproject.toml
├── alembic.ini
├── AGENT_PLAN.md
├── API_DOCS.md
└── plan.md
```

---

## Typical workflow

1. `mailmind auth connect`  
2. `mailmind fetch --limit 50` — ingests **up to 50 new** Gmail messages not yet present in SQLite (IDs you already synced are **`skipped`**; bodies are not re-downloaded).  
3. `mailmind classify` — **background by default** (use **`--foreground`** to stay in the terminal). Same classify/embed/rules pipeline; **`mailmind classification-jobs list`** / **`show`** tracks progress and history. Default **10 unclassified** messages; **`--classify-only`** / **`--reclassify`** behave as above.  
4. Optional: `mailmind embed --all` to backfill vectors after `--classify-only` or partial failures  
5. Optional: `mailmind rules add ...` then `mailmind rules run --dry-run`  
6. `mailmind ask "What needs my attention this week?"`  
7. Optional: `mailmind run trash --dry-run --limit 5` then inspect `mailmind run status --batch-id ...`  
8. Optional: `mailmind serve` and use [API_DOCS.md](API_DOCS.md) for HTTP clients  

---

## Development

```bash
source .venv/bin/activate
pytest tests/ -v
ruff check mailmind tests
mailmind doctor
```

Conventions used in this codebase (see [AGENT_PLAN.md](AGENT_PLAN.md) § Key Conventions): Rich for output, `MAILMIND_` env overrides, Alembic after schema changes, dry-run defaults for destructive API actions, exponential backoff on Gmail calls.

---

## Documentation index

| Document | Contents |
|----------|----------|
| [API_DOCS.md](API_DOCS.md) | REST API reference (endpoints, payloads, examples) |
| [AGENT_PLAN.md](AGENT_PLAN.md) | Build phases, implementation notes, env quick reference |
| [CHANGELOG.md](CHANGELOG.md) | Notable CLI/service changes, features, fixes |
| [plan.md](plan.md) | Original product/schema design |
| [.env.example](.env.example) | Environment variables template |

Changelog summaries are grouped by date (**newest first**). For smaller projects this file doubles as lightweight release notes.
