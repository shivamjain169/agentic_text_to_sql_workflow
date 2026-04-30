# Text-to-SQL Agent — Production-Grade POC

A modular, agentic system that converts natural-language questions into safe,
read-only SQL queries, executes them against PostgreSQL, and returns structured
data alongside a plain-English explanation.

---

## Architecture

```
User HTTP request
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│  FastAPI  (app/main.py)                                     │
│  ├── RequestLoggingMiddleware  (request-id, timing)         │
│  ├── POST /api/v1/chat         → chat.py route              │
│  ├── GET  /api/v1/schema       → schema view                │
│  └── GET  /health              → health check               │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  AgentOrchestrator  (app/agents/orchestrator.py)            │
│                                                             │
│  PLAN ──► VALIDATE ──► ACT ──► OBSERVE ──► REFLECT         │
│   │                                            │            │
│   │  PromptBuilder       SQLValidator          │            │
│   │  LLMService          QueryExecutor         │            │
│   │  SchemaManager       ResponseFormatter     │            │
│   └────────────── RetryEngine (max 2 retries) ─┘            │
└─────────────────────────────────────────────────────────────┘
                       │
           ┌───────────┴───────────┐
           ▼                       ▼
    AsyncTTLCache             PostgreSQL
   (query results,          (read-only user,
    schema metadata)         asyncpg pool)
```

### Component map

| Layer | File | Responsibility |
|---|---|---|
| API | `app/api/routes/chat.py` | HTTP endpoints, error mapping |
| API | `app/api/middleware/logging.py` | Request-id, timing headers |
| Agent | `app/agents/orchestrator.py` | PLAN→VALIDATE→ACT→OBSERVE→REFLECT loop |
| Agent | `app/agents/retry_engine.py` | Attempt tracking, retry decision |
| Service | `app/services/llm_service.py` | OpenAI abstraction, SQL extraction |
| Service | `app/services/sql_validator.py` | Safety & structural validation |
| Service | `app/services/schema_manager.py` | Dynamic schema fetch & cache |
| Service | `app/services/prompt_builder.py` | System/user/correction prompts |
| Service | `app/services/query_executor.py` | Async SQL execution with timeout |
| Service | `app/services/response_formatter.py` | Result → ChatResponse |
| DB | `app/db/connection.py` | AsyncEngine singleton |
| Utils | `app/utils/cache.py` | Async TTLCache (queries + schema) |
| Utils | `app/utils/sanitizer.py` | Input cleaning, injection detection |
| Config | `app/core/config.py` | Pydantic-settings from .env |

---

## Security Model

| Control | Implementation |
|---|---|
| Only SELECT allowed | `SQLValidator` checks `stmt.get_type() == "SELECT"` |
| No DDL/DML keywords | Token-level scan with deny-list |
| No multi-statement injection | `sqlparse.parse()` → reject if >1 statement |
| LIMIT enforced | Auto-added / capped if absent or too large |
| Read-only DB credentials | `readonly_user` role in `init.sql` |
| Query timeout | `asyncio.timeout(db_query_timeout)` in executor |
| Input sanitisation | Unicode normalise, strip control chars, detect prompt injection |
| No schema leakage | `DETAIL`/`HINT`/`CONTEXT` stripped from DB error messages |

---

## Quick Start

### Option A — Docker Compose (recommended)

```bash
# 1. Clone and enter the repo
cd text-sql-poc

# 2. Set your OpenAI key
export OPENAI_API_KEY=sk-...

# 3. Start everything
docker compose -f docker/docker-compose.yml up --build

# 4. Test
curl -X POST http://localhost:8000/api/v1/chat \
     -H "Content-Type: application/json" \
     -d '{"query": "How many customers do we have?"}'
```

### Option B — Local Python

```bash
# Prerequisites: Python 3.12+, PostgreSQL 14+

# 1. Create virtual environment
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env — set OPENAI_API_KEY and DB credentials

# 4. Create the database and seed data
psql -U postgres -c "CREATE DATABASE textsql_db;"
psql -U postgres -d textsql_db -f docker/init.sql

# 5. Run the API
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## API Reference

### `POST /api/v1/chat`

Ask a natural-language question.

**Request**
```json
{
  "query": "What are the top 5 customers by total spend?",
  "session_id": "optional-session-id",
  "context": []
}
```

**Response**
```json
{
  "query": "What are the top 5 customers by total spend?",
  "sql": "SELECT c.name, SUM(o.total_amount) AS total_spend FROM customers c JOIN orders o ON c.id = o.customer_id GROUP BY c.name ORDER BY total_spend DESC LIMIT 5",
  "data": [
    {"name": "Isabelle Moore", "total_spend": 209.00},
    ...
  ],
  "row_count": 5,
  "explanation": "Isabelle Moore leads with $209 in total spending, followed by ...",
  "error": null,
  "attempts": [{"attempt_number": 1, "success": true, ...}],
  "cached": false,
  "execution_time_ms": 312.5
}
```

### `GET /api/v1/schema`

Returns the full schema as seen by the agent.

### `POST /api/v1/schema/refresh`

Invalidates the schema cache.
```json
{ "confirm": true }
```

### `GET /health`

```json
{
  "status": "ok",
  "version": "1.0.0",
  "db_connected": true,
  "llm_configured": true
}
```

---

## Sample Questions

These work against the seeded e-commerce database:

```
How many customers do we have?
What are the top 5 best-selling products?
Show me all orders placed in the last 30 days.
Which customers have never placed an order?
What is the average order value?
Total revenue per product category?
How many orders are in each status?
Which products have a rating above 4?
What is the most popular product by quantity sold?
Show me orders over $100 placed this month.
```

---

## Running Tests

```bash
# Unit tests only (no DB or LLM needed)
pytest tests/unit/ -v

# All tests including integration (mocked DB/LLM)
pytest -v

# With coverage
pip install pytest-cov
pytest --cov=app --cov-report=term-missing
```

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | — | **Required.** OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o` | Model name |
| `DB_HOST` | `localhost` | PostgreSQL host |
| `DB_NAME` | `textsql_db` | Database name |
| `DB_USER` | `readonly_user` | **Must be read-only** |
| `DEFAULT_QUERY_LIMIT` | `100` | LIMIT added when absent |
| `MAX_QUERY_LIMIT` | `1000` | Hard cap on LIMIT |
| `MAX_RETRIES` | `2` | Agent retry count |
| `DB_QUERY_TIMEOUT` | `30` | Per-query wall-clock limit (s) |
| `CACHE_TTL` | `300` | Query result cache TTL (s) |
| `SCHEMA_CACHE_TTL` | `600` | Schema cache TTL (s) |
| `ALLOWED_TABLES` | `` (all) | Comma-separated table allow-list |
| `DEBUG` | `false` | Verbose console logging |

---

## Extending the System

**Swap the LLM provider** — implement `BaseLLMService` in `app/services/llm_service.py`
and return your class from `create_llm_service()`.

**Add RBAC** — inject an allowed-tables list per user into `SQLValidator` and
`SchemaManager` from the auth context.

**Add streaming** — replace the `/chat` POST with a Server-Sent Events endpoint;
stream LLM tokens and flush rows incrementally from the executor.

**Persist conversation history** — store turns in Redis keyed by `session_id` and
pass them to `PromptBuilder.build_user_prompt()`.
