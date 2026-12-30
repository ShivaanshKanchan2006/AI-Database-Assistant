# AI Database Assistant

A Django application for employees to question an authorized PostgreSQL database using a local Ollama model, or browse its permitted tables directly. The interface retains the chat and database viewer design, with a collapsible navigation panel on smaller screens.

## Setup (Windows PowerShell)

Requirements: Python 3.12+, an existing PostgreSQL business database, Ollama, and Node.js 20+ **only for frontend development tests**.

```powershell
git clone https://github.com/ShivaanshKanchan2006/AI-Database-Assistant.git
cd AI-Database-Assistant
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen2.5-coder:7b
# Start Ollama if it is not already running.
$env:BUSINESS_DB_URI = "postgresql://assistant_reader:YOUR_PASSWORD@localhost:5432/YOUR_DATABASE"
$env:OLLAMA_URL = "http://localhost:11434"
$env:OLLAMA_MODEL = "qwen2.5-coder:7b"
# Optional stable secret for local development; choose a random value and never commit it.
$env:DJANGO_SECRET_KEY = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Open http://127.0.0.1:8000/. The application uses SQLite for accounts, conversations, permissions and audit logs. Existing migrations and records are preserved. Back up an existing SQLite database before applying migrations.

In Django Admin (`/admin/`), create a role with permissions such as:

```json
{"allowed_tables": ["customers", "orders"]}
```

Assign the role to an employee user. Even superusers need an assigned application role to query business data. Only actual permitted base tables in PostgreSQL's `public` schema are exposed.

**Use a dedicated PostgreSQL login with only USAGE on the relevant schema and SELECT on explicitly authorized tables.** Do not use a superuser, table owner, or a login with write privileges, extension execution privileges or broad system access. The application checks SQL syntax, physical table references, function policy and role membership; it also uses a read-only session and PostgreSQL timeouts. No parser is a replacement for database-enforced privileges. Keep PostgreSQL, Django and SQLGlot updated; run security regression tests before deployment.

## Features

- Persistent per-user conversations and messages; search, delete, regenerate, copy, feedback and context-aware queries.
- Local AI generates validated SQL; chat displays natural-language result status, scalar answers and expandable SQL/data cards.
- Raw query rows are not stored in SQLite. Historical answers retain query metadata while permissions are still valid; regenerate to fetch fresh data. Prompt text (including user-approved text attachments) and generated SQL are recorded.
- Browse authorized tables with search, column filters, sorting, pagination, column visibility and resizing, selection, and CSV export.
- Profile, role and connection status; server configuration remains administrator-controlled.
- Export all filtered records (up to 10,000 rows) or the currently selected visible rows (preview values; if a value is truncated, clear the selection and use the full filtered export). Query previews return at most 500 rows. Large text cell previews are truncated.
- Attach small UTF-8 text/CSV/Markdown/SQL/JSON files as visible question text, within the same 4,000-character limit. Attachments are not executed, imported, or separately uploaded.
- Existing `/api/execute-query/` and `/api/query-history/` are retained for legacy clients; new chat and viewer APIs use positional rows to preserve duplicate join columns.

## Configuration

Settings are read from environment variables, not committed connection strings.

| Variable | Default |
|---|---|
| `BUSINESS_DB_URI` | Empty; configure before using database features |
| `OLLAMA_URL` | http://localhost:11434 |
| `OLLAMA_MODEL` | qwen2.5-coder:7b |
| `DJANGO_DEBUG` | 1 for local development |
| `DJANGO_SECRET_KEY` | Random per process in development; mandatory otherwise |
| `DJANGO_ALLOWED_HOSTS` | localhost,127.0.0.1 |

For deployment set `DJANGO_DEBUG=0`, a strong persistent secret, valid allowed hosts, HTTPS, and a production WSGI/ASGI server. Configure reverse proxy, static file serving and backups. Use database least privilege and separate monitoring. Rotate any secret previously committed to the repository.

## Testing

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test
npm install
$env:PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
npm test
```

Python tests cover validation, application routes, authentication, CSRF, XSS prevention, chat isolation, feedback, permission revocation and database contracts. DOM tests use the actual Django templates and mocked fetch responses.

For real PostgreSQL integration tests, create a **disposable empty test database**, run `tests/postgres_fixture.sql` as its administrator, set `TEST_BUSINESS_DB_URI` to the fixture's read-only `assistant_reader` login, and rerun `manage.py test`. Set a password and appropriate authentication rules for the test user if required. The tests verify actual schema discovery, permission enforcement, connection cleanup, joins, filters, result caps, and a complete SQL query flow with mocked and local HTTP-stub Ollama responses. Do not run the fixture against production.

For production use, validate the interface with your actual PostgreSQL schema and a running Ollama model. Automated tests use a disposable database and an Ollama-compatible HTTP stub; they do not validate model accuracy. Model-generated SQL can be imperfect and some advanced PostgreSQL functions are intentionally blocked by the conservative validator. Table results and export limits are intentional safeguards.
