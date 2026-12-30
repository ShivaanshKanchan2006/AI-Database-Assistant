# AI Database Assistant

**Ask questions in plain English. Query only the data you're authorized to see.**

AI Database Assistant is a local-first, role-aware natural language interface for PostgreSQL. It connects an Ollama language model to a Django application that discovers authorized database schemas, generates SQL, validates it, and executes it through a restricted read-only database connection.

[![Integration checks](https://github.com/ShivaanshKanchan2006/AI-Database-Assistant/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/ShivaanshKanchan2006/AI-Database-Assistant/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.0-092E20?logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-supported-4169E1?logo=postgresql&logoColor=white)
![Ollama](https://img.shields.io/badge/Inference-Ollama-111111)

[Features](#features) · [Architecture](#architecture) · [Quick start](#quick-start) · [Security](#security-model) · [Testing](#testing) · [Roadmap](#roadmap)

> **Project status:** The integrated interface and PostgreSQL query pipeline are implemented and regression-tested. This is a working development prototype, not a security-certified production service. PostgreSQL is the supported database today.

## Why this project?

Database exploration normally requires SQL knowledge and direct database access. This project gives an authenticated user two complementary ways to interact with the same permitted data: a natural-language chat interface and a structured table viewer. Unlike sending arbitrary model output directly to a database, each generated query passes through an explicit validation and authorization pipeline.

## Features

| Feature | What it does |
| --- | --- |
| **Natural-language SQL** | Generates PostgreSQL SELECT queries using a locally configured Ollama model and the user's authorized schema. |
| **Conversational workflow** | Maintains per-user chats, context, search, regeneration, feedback, copying, and query history. |
| **Inspectable results** | Shows result summaries, generated SQL, database metadata and expandable data tables. |
| **Database viewer** | Browse permitted tables, search, sort, filter, paginate, select rows, resize or hide columns, and export CSV. |
| **Role-based access** | Django accounts and roles define allowed tables; schema discovery and query execution enforce the effective allowlist. |
| **Audit trail** | Records query prompts, generated SQL, outcomes and errors, including blocked attempts. |
| **Local-first inference** | No cloud AI API key is required for the default Ollama configuration. |
| **Responsive interface** | Desktop chat and database workspace with compact navigation on smaller screens. |

Example questions (adjust these to match your database schema):

- Show me the five customers with the highest total order value.
- Which products are low on inventory?
- What was the total sales amount by month?
- Now sort those results by amount in descending order.

The model must generate a valid, authorized query; these are examples, not guaranteed results for every schema.

## Architecture

```mermaid
flowchart TD
    U["Authenticated user"] --> UI["Chat / Database viewer"]
    UI --> API["Django views and services"]
    API --> RBAC["Role and table permissions"]
    RBAC --> SCHEMA["Authorized schema discovery"]
    SCHEMA --> LLM["Ollama: natural language to SQL"]
    LLM --> VALIDATE["SQLGlot parser and validation"]
    VALIDATE -->|Allowed SELECT| PG["PostgreSQL read-only connection"]
    VALIDATE -->|Rejected| ERROR["Block query and return error"]
    RBAC -->|Direct table browsing| PG
    PG --> R["Structured results / CSV"]
    R --> UI
    API --> AUDIT["Accounts, chats and query audit"]
    ERROR --> AUDIT
    AUDIT --> APPDB[("Application SQLite database")]
```

**Request flow:** Authenticate → resolve allowed tables → retrieve the permitted schema → generate SQL → validate and authorize → execute with a read-only PostgreSQL role → display results and record an audit outcome.

The application database is separate from the queried business database. Local setup uses SQLite for accounts, roles, conversations and audit records. Raw returned business rows are not persisted in chat history; regenerate an historical answer to retrieve fresh, authorized results.

### Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python, Django |
| Frontend | Django templates, vanilla JavaScript, CSS |
| Business database | PostgreSQL, psycopg2 |
| Application state | SQLite by default |
| Inference | Ollama HTTP API; default model `qwen2.5-coder:7b` |
| SQL policy | SQLGlot AST parsing and allowlist validation |
| Tests | Django test suite, real PostgreSQL integration, jsdom, GitHub Actions |

## Quick start

### Prerequisites

- Python 3.12 or later
- PostgreSQL with a database containing the tables you want to query
- [Ollama](https://ollama.com/) installed and running for natural-language queries
- Git
- Node.js 20+ and npm **only if running frontend development tests**

### 1. Clone and install

**Windows PowerShell**

```powershell
git clone https://github.com/ShivaanshKanchan2006/AI-Database-Assistant.git
cd AI-Database-Assistant
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Linux / macOS**

```bash
git clone https://github.com/ShivaanshKanchan2006/AI-Database-Assistant.git
cd AI-Database-Assistant
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. Prepare Ollama and PostgreSQL

Run `ollama pull qwen2.5-coder:7b` and start Ollama if it is not already running. A smaller compatible model can be configured with `OLLAMA_MODEL`.

Create a dedicated read-only database login. For example, run the following using an administrator in the intended business database through `psql`, replacing the example table names with the ones you actually want the application to access.

```sql
CREATE ROLE assistant_reader LOGIN;
\password assistant_reader
GRANT USAGE ON SCHEMA public TO assistant_reader;
GRANT SELECT ON public.customers, public.orders TO assistant_reader;
```

The role must not own business tables, be a superuser, inherit write privileges or have broad access to unrelated tables. Review any privileges inherited through `PUBLIC` and other roles. Use a URL-encoded password in the database connection URI when it contains special characters.

### 3. Configure the application

**Windows PowerShell**

```powershell
$env:BUSINESS_DB_URI = "postgresql://assistant_reader:YOUR_PASSWORD@localhost:5432/YOUR_DATABASE"
$env:OLLAMA_URL = "http://localhost:11434"
$env:OLLAMA_MODEL = "qwen2.5-coder:7b"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

**Linux / macOS** (with the virtual environment activated)

```bash
export BUSINESS_DB_URI="postgresql://assistant_reader:YOUR_PASSWORD@localhost:5432/YOUR_DATABASE"
export OLLAMA_URL="http://localhost:11434"
export OLLAMA_MODEL="qwen2.5-coder:7b"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) to sign in. Back up an existing application database before running migrations.

### 4. Grant application permissions

1. Sign in to [Django Admin](http://127.0.0.1:8000/admin/) with your superuser account.
2. Create a role, then set its `permissions` JSON to the allowed tables:

   ```json
   {"allowed_tables": ["customers", "orders"]}
   ```

3. Create or select an employee user and assign the role.
4. Sign in as that user. Open **Settings** to see connection status, then use **Chat** or **Database Viewer**.

Even a Django superuser needs an assigned application role to query business data. The table allowlist is the union of the user's roles, restricted to actual permitted base tables in PostgreSQL's `public` schema.

## Configuration

These settings are read from environment variables.

| Variable | Default | Purpose |
| --- | --- | --- |
| `BUSINESS_DB_URI` | Empty | Connection URI for the restricted business database login. |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama API base URL. |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Model to use for SQL generation. |
| `DJANGO_DEBUG` | `1` | Local development mode; use `0` for deployment. |
| `DJANGO_SECRET_KEY` | Random per process in development | Set a strong, persistent secret outside development. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated permitted hosts. |

Never commit database credentials, API tokens or secret keys.

## Security model

The application applies multiple controls rather than relying solely on instructions to an LLM:

- **Authentication and isolation:** Session authentication, CSRF protection, per-user conversation ownership and role-based table permissions.
- **Schema minimization:** Only authorized table metadata is supplied to the SQL generation pipeline.
- **Fail-closed SQL validation:** Parses the SQL AST, checks physical table references and allowed functions, and rejects unsupported or unsafe statements, including writes and multi-statement queries.
- **Restricted execution:** Dedicated read-only PostgreSQL credentials, restricted search path, read-only database sessions, statement timeouts and row limits.
- **Auditability:** Query attempts and outcomes are recorded; raw business result rows are not stored in application history. Prompts, including attachment text, and generated SQL may contain sensitive information and should be protected accordingly.
- **Safe display:** Template autoescaping and CSV formula-injection safeguards.

Current safeguards include a 15-second database statement timeout, a 500-row chat preview, a 10,000-row full filtered export limit, and a 4,000-character chat input limit. Small UTF-8 text attachments become part of the visible prompt; files are not executed or imported.

These controls are defense-in-depth, not a guarantee of security. For a production deployment, use HTTPS, a production WSGI/ASGI server, static-file serving, strong persistent secrets, appropriate database grants, backups, monitoring, rate limiting and an independent security review. Model-generated SQL and responses must be treated as fallible.

## API overview

All application APIs require an authenticated session; state-changing requests are CSRF-protected.

| Endpoint | Purpose |
| --- | --- |
| `GET/POST /api/chats/` | List, search or create conversations |
| `GET/DELETE /api/chats/<id>/` | Retrieve history or delete a conversation |
| `POST /api/chats/send/` | Start a conversation with a question |
| `POST /api/chats/<id>/messages/` | Send a follow-up question |
| `POST /api/messages/<id>/regenerate/` | Regenerate a previous answer |
| `POST /api/messages/<id>/feedback/` | Record response feedback |
| `GET /api/database/tables/` | List authorized tables |
| `GET /api/database/tables/<table>/schema/` | Inspect table metadata |
| `GET /api/database/tables/<table>/rows/` | Paginated and filtered table data |
| `GET /api/database/tables/<table>/export/` | Export filtered records |
| `GET /api/health/` | Database and inference connection status |
| `GET /api/profile/` | User profile and permissions |

The legacy `/api/execute-query/` and `/api/query-history/` endpoints remain supported.

## Project structure

```text
AI-Database-Assistant/
├── ai_db_assistant/        # Django configuration and entry points
├── core/
│   ├── ai/                 # Prompt construction and Ollama orchestration
│   ├── connectors/         # Database interface, PostgreSQL and SQL policy
│   ├── services/           # Chat lifecycle and query execution
│   ├── migrations/         # Application database schema
│   ├── static/core/        # Styles and JavaScript
│   ├── templates/core/     # Interface and reusable components
│   ├── models.py           # Roles, users, chats and audit logs
│   ├── views.py            # Pages and JSON APIs
│   └── urls.py
├── tests/                  # DOM tests and disposable PostgreSQL fixture
├── .github/workflows/      # Integration CI
├── manage.py
└── requirements.txt
```

## Testing

With the Python virtual environment activated:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
npm ci
npm test
```

For Windows without an activated virtual environment, use `.\.venv\Scripts\python.exe` and set `$env:PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path` before `npm test`.

For the complete integration suite, initialize a **disposable empty PostgreSQL test database** as an administrator using [tests/postgres_fixture.sql](tests/postgres_fixture.sql), configure a password for its `assistant_reader` role, and set `TEST_BUSINESS_DB_URI` to that role's URI. Then rerun the Django tests. Never execute this fixture against production.

CI verifies Django configuration and migrations, real PostgreSQL queries and permissions, the Ollama-compatible HTTP contract, chat isolation, XSS/CSRF defenses, export behavior, and frontend DOM interactions. The merge validation completed 21 Django and 5 frontend tests. Test coverage verifies the integration contract, not the quality of a real language model's SQL output.

## Deployment

Local development and normal application code live on `master`. The separate [demo-hosting branch](https://github.com/ShivaanshKanchan2006/AI-Database-Assistant/tree/demo-hosting) contains an authenticated Render demo deployment with synthetic PostgreSQL data and a clearly labeled preset SQL provider. This temporary demo does not use a live LLM or real enterprise data; its free database is time-limited. Deployment-specific settings are intentionally not merged into the application branch.

## Roadmap

The next milestone is to turn the connected prototype into a measurable, reliable database copilot, **before** expanding to more database engines.

| Priority | Milestone | Completion criteria |
| --- | --- | --- |
| P0 | Real model evaluation | Build a versioned natural-language/SQL benchmark on a disposable dataset; evaluate actual Ollama models for execution accuracy, latency, and blocked unsafe requests. |
| P1 | Improve SQL generation | Add structured error recovery with bounded retries, better schema/relationship selection, ambiguity handling, and transparent query status. Keep all retries behind the same validator. |
| P1 | Security and observability | Add request rate/concurrency limits, stronger audit retention controls, query metrics, database-enforced least privilege tests and adversarial SQL/prompt tests. |
| P2 | Better onboarding and deployment | Provide an optional seeded local environment, guided configuration, reproducible container setup, and verified desktop/mobile browser tests. |
| P2 | Result analysis | Add optional charts, aggregate summaries and saved queries derived from actual authorized results, with clear result provenance. |
| P3 | Multiple database connectors | Formalize connector capabilities and add independent validation policies per dialect; consider Oracle and other engines only after PostgreSQL has a reliable benchmark. |

Future capabilities are proposals, not features already implemented.

## Contributing

Use focused branches and pull requests. Include tests for behavior changes, preserve the SQL authorization boundary, and run both Django and frontend tests before requesting a merge. Report suspected vulnerabilities privately rather than publishing secrets or live database details in an issue.

The repository does not currently declare a license; consult the owner before redistributing its code.
