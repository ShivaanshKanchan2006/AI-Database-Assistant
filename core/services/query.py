"""Single query execution pipeline shared by legacy and conversational APIs."""
import logging
import time
import psycopg2
from django.conf import settings
from core.models import AuditLog
from core.ai.orchestrator import AIOrchestrator
from deployment.presets import DemoPromptError
from core.connectors.postgres import PostgresConnector
from core.connectors.validator import SecurityException

logger = logging.getLogger(__name__)


def connector():
    return PostgresConnector(settings.BUSINESS_DB_URI)


def cell_value(value, *, preview=True):
    if isinstance(value, memoryview):
        return "[binary data]"
    if isinstance(value, bytes):
        return "[binary data]"
    if isinstance(value, str):
        return value[:4000] + "… [truncated]" if preview and len(value) > 4000 else value
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 9007199254740991:
        return str(value)
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        import math
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (list, tuple, dict)):
        import json
        # A bounded JSON preview avoids deeply nested values and keeps table cells readable.
        if preview:
            text = json.dumps(value, default=str, ensure_ascii=False)
            return text[:4000] + "… [truncated]" if len(text) > 4000 else text
        return json.dumps(value, default=str, ensure_ascii=False)
    return str(value)


def serialize_rows(rows):
    return [[cell_value(value) for value in row] for row in rows]


def execute(user, prompt, context=None):
    start = time.monotonic()
    raw_sql = ""
    error = ""
    result = None
    code = 200
    status = AuditLog.STATUS_SUCCESS
    try:
        permissions = user.get_allowed_tables()
        if not permissions:
            raise SecurityException("You have no authorized tables.")
        with connector() as db:
            allowed = set(db.list_tables(permissions))
            if not allowed:
                raise SecurityException("No authorized tables are available.")
            raw_sql = AIOrchestrator.generate_sql(prompt, db, allowed, context)
            columns, rows, truncated, safe_sql, tables = db.execute_query(raw_sql, allowed)
            result = {
                "generated_sql": safe_sql, "tables": sorted(tables),
                "execution_time_ms": round((time.monotonic() - start) * 1000),
                "columns": columns, "row_count": len(rows), "column_count": len(columns),
                "query_type": "SELECT", "truncated": truncated, "rows": serialize_rows(rows),
            }
    except DemoPromptError as exc:
        status, code, error = AuditLog.STATUS_ERROR, 422, str(exc)
    except SecurityException as exc:
        status, code, error = AuditLog.STATUS_BLOCKED, 403, str(exc)
    except TimeoutError:
        status, code, error = AuditLog.STATUS_ERROR, 504, "AI generation timed out. Please retry."
    except psycopg2.errors.QueryCanceled:
        status, code, error = AuditLog.STATUS_ERROR, 504, "Database query timed out."
    except (psycopg2.OperationalError, RuntimeError):
        status, code, error = AuditLog.STATUS_ERROR, 503, "The database or local AI is unavailable. Check Settings."
        logger.warning("Query service unavailable", exc_info=True)
    except Exception:
        status, code, error = AuditLog.STATUS_ERROR, 422, "The query could not be executed. Try rephrasing your question."
        logger.warning("Query execution failed", exc_info=True)
    audit = AuditLog.objects.create(user=user, nl_prompt=prompt, generated_sql=raw_sql,
                                    execution_status=status, error_message=error or None)
    return result, audit, error, code


def answer(result):
    if result["row_count"] == 0:
        return "No matching records were found."
    count = result["row_count"]
    if result["truncated"]:
        return f"Found more than {count} matching rows. The first {count} are shown; narrow your question for fewer results."
    return f"Found {count} matching {'row' if count == 1 else 'rows'} across {', '.join(result['tables'])}. Expand Database Results to inspect the data."
