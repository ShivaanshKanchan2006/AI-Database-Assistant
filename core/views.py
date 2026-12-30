import csv
import json
import logging
import math
from functools import wraps
from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.db.models import Q
from django.views.decorators.cache import never_cache
from numbers import Number
from django.shortcuts import render, redirect
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.csrf import csrf_failure as default_csrf_failure
from django.views.decorators.http import require_GET
from django.views.decorators.csrf import ensure_csrf_cookie
import requests
import psycopg2

from .models import AuditLog, Conversation, Message
from .connectors.validator import SecurityException
from .services import query, chat

logger = logging.getLogger(__name__)


def error(message, status=400):
    return JsonResponse({"status": "error", "error": message}, status=status)


def csrf_failure(request, reason=""):
    if request.path.startswith("/api/"):
        return error("Session verification failed. Refresh the page and retry.", 403)
    return default_csrf_failure(request, reason=reason)


def api(*methods):
    def decorator(fn):
        @wraps(fn)
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return error("Please sign in again.", 401)
            if request.method not in methods:
                response = error("Method not allowed.", 405)
                response["Allow"] = ", ".join(methods)
                return response
            try:
                response = fn(request, *args, **kwargs)
            except RequestDataTooBig:
                response = error("Request is too large.", 413)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                response = error(str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else "Invalid request.")
            except SecurityException as exc:
                response = error(str(exc), 403)
            except (Conversation.DoesNotExist, Message.DoesNotExist, LookupError):
                response = error("Not found or unavailable.", 404)
            except psycopg2.errors.QueryCanceled:
                response = error("Database request timed out.", 504)
            except (psycopg2.Error, RuntimeError):
                logger.warning("Database service unavailable", exc_info=True)
                response = error("Database unavailable. Check Settings.", 503)
            except Exception:
                logger.exception("API request failed")
                response = error("Request failed.", 500)
            response["Cache-Control"] = "no-store"
            return response
        return wrapped
    return decorator


def body(request):
    if request.content_type != "application/json":
        raise ValueError("Expected a JSON request.")
    payload = json.loads(request.body)
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object.")
    return payload


def prompt_from(payload, key="message"):
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 4000 or "\x00" in value:
        raise ValueError("Enter a question of 1–4000 characters.")
    return value.strip()


def conversation_json(conversation):
    return {"id": conversation.id, "title": conversation.title,
            "updated_at": timezone.localtime(conversation.updated_at).strftime("%b %d, %H:%M")}


def message_html(request, data):
    return render_to_string("core/components/chat_message.html", {"message": data}, request=request)


@login_required
def query_dashboard(request):
    return redirect("chat")


@login_required
@never_cache
@ensure_csrf_cookie
@require_GET
def chat_page(request):
    return render(request, "core/chat.html", {"active_page": "chat", "demo_mode": getattr(settings, "DEMO_MODE", False)})


@login_required
@never_cache
@ensure_csrf_cookie
@require_GET
def database_page(request):
    return render(request, "core/database_viewer.html", {"active_page": "database",
        "database_error": {"type": "database_offline", "title": "Database unavailable",
                           "description": "Retry this request.", "retry_id": "retry-database"}})


@login_required
@never_cache
@ensure_csrf_cookie
@require_GET
def settings_page(request):
    return render(request, "core/settings.html", {"active_page": "settings", "model": settings.OLLAMA_MODEL, "demo_mode": getattr(settings, "DEMO_MODE", False),
                                                  "roles": request.user.roles.all(),
                                                  "tables": sorted(request.user.get_allowed_tables())})


@api("GET", "POST")
def conversations(request):
    if request.method == "POST":
        conversation = Conversation.objects.create(user=request.user)
        return JsonResponse({"chat": conversation_json(conversation)}, status=201)
    search = request.GET.get("q", "")[:120]
    chats = request.user.conversations.all()
    if search:
        chats = chats.filter(Q(title__icontains=search) | Q(messages__role=Message.USER, messages__content__icontains=search)).distinct()
    return JsonResponse({"chats": [conversation_json(c) for c in chats[:200]]})


@api("GET", "DELETE")
def conversation_detail(request, chat_id):
    conversation = request.user.conversations.get(pk=chat_id)
    if request.method == "DELETE":
        token = chat.claim(conversation)
        if not token:
            return error("Conversation is generating a response. Try again when it finishes.", 409)
        try:
            conversation.delete()
        finally:
            chat.release(conversation, token)
        return JsonResponse({"status": "success"})
    allowed = request.user.get_allowed_tables()
    before = request.GET.get("before")
    messages_qs = conversation.messages.all()
    if before:
        if not before.isdigit() or len(before) > 18:
            raise ValueError("Invalid message cursor.")
        messages_qs = messages_qs.filter(id__lt=int(before))
    messages = list(messages_qs.order_by("-id")[:200])[::-1]
    return JsonResponse({"chat": conversation_json(conversation),
                         "messages": [chat.serialize(m, allowed) for m in messages],
                         "html": "".join(message_html(request, chat.serialize(m, allowed)) for m in messages),
                         "older_messages": messages_qs.count() > len(messages), "oldest_id": messages[0].pk if messages else None})


@api("POST")
def send_message(request, chat_id=None):
    prompt = prompt_from(body(request))
    if chat_id is None:
        conversation = Conversation.objects.create(user=request.user)
    else:
        conversation = request.user.conversations.get(pk=chat_id)
    token = chat.claim(conversation)
    if not token:
        return error("A response is already being generated for this conversation.", 409)
    try:
        if not conversation.messages.exists():
            conversation.title = " ".join(prompt.split())[:100]
            conversation.save(update_fields=["title", "updated_at"])
        user_message = Message.objects.create(conversation=conversation, role=Message.USER, content=prompt)
        message, result, code = chat.respond(conversation, user_message)
        allowed = request.user.get_allowed_tables()
        data = [chat.serialize(user_message, allowed), chat.serialize(message, allowed, result)]
        return JsonResponse({"chat": conversation_json(conversation), "messages": data,
                             "html": "".join(message_html(request, m) for m in data),
                             "query_status": code}, status=201)
    finally:
        chat.release(conversation, token)



@api("POST")
def regenerate(request, message_id):
    original = Message.objects.select_related("conversation", "reply_to").get(
        pk=message_id, role=Message.ASSISTANT, conversation__user=request.user)
    if not original.reply_to or original.reply_to.conversation_id != original.conversation_id:
        return error("Original question is unavailable.", 404)
    token = chat.claim(original.conversation)
    if not token:
        return error("A response is already being generated for this conversation.", 409)
    try:
        message, result, code = chat.respond(original.conversation, original.reply_to)
        data = chat.serialize(message, request.user.get_allowed_tables(), result)
        return JsonResponse({"chat": conversation_json(original.conversation), "message": data,
                             "html": message_html(request, data), "query_status": code}, status=201)
    finally:
        chat.release(original.conversation, token)



@api("POST")
def feedback(request, message_id):
    message = Message.objects.get(pk=message_id, role=Message.ASSISTANT, conversation__user=request.user)
    value = body(request).get("feedback")
    if value not in ("up", "down", ""):
        raise ValueError("Invalid feedback.")
    message.feedback = value
    message.save(update_fields=["feedback"])
    return JsonResponse({"feedback": value})


@api("POST")
def execute_ai_query(request):
    # Preserve the legacy response contract; the new chat API uses positional rows.
    prompt = prompt_from(body(request), "user_query")
    result, audit, err, code = query.execute(request.user, prompt)
    if not result:
        return error(err, code)
    return JsonResponse({"status": "success", "generated_sql": result["generated_sql"],
                         "data": {"columns": result["columns"],
                                  "rows": [dict(zip(result["columns"], row)) for row in result["rows"]],
                                  "row_count": result["row_count"], "truncated": result["truncated"]}})


@api("GET")
def get_query_history(request):
    logs = AuditLog.objects.filter(user=request.user, execution_status=AuditLog.STATUS_SUCCESS)[:10]
    return JsonResponse({"status": "success", "history": [
        {"id": l.id, "prompt": l.nl_prompt, "time": timezone.localtime(l.timestamp).strftime("%b %d, %H:%M")} for l in logs
    ]})


@api("GET")
def tables(request):
    with query.connector() as db:
        names = db.list_tables(request.user.get_allowed_tables())
    return JsonResponse({"tables": [{"name": name} for name in names]})


@api("GET")
def schema(request, table):
    with query.connector() as db:
        metadata = db.table_metadata(table, request.user.get_allowed_tables())
    return JsonResponse({"table": metadata})


def browse_params(request):
    params = request.GET
    try:
        page, size = int(params.get("page", "1")), int(params.get("page_size", "50"))
    except ValueError:
        raise ValueError("Invalid pagination.")
    if not 1 <= page <= 100000 or size not in (25, 50, 100, 250):
        raise ValueError("Invalid pagination.")
    search = params.get("search", "")
    filters = json.loads(params.get("filters", "{}"))
    if len(search) > 200 or "\x00" in search or not isinstance(filters, dict) or len(filters) > 20 or any(
        not isinstance(v, str) or len(v) > 200 or "\x00" in v for v in filters.values()
    ):
        raise ValueError("Invalid filters.")
    return dict(page=page, page_size=size, search=search, filters=filters,
                sort=params.get("sort", ""), direction=params.get("direction", "asc"))


@api("GET")
def table_rows(request, table):
    params = browse_params(request)
    with query.connector() as db:
        meta, rows, total = db.browse(table, request.user.get_allowed_tables(), **params)
    pages = max(1, math.ceil(total / params["page_size"]))
    values = query.serialize_rows(rows)
    columns = [c["name"] for c in meta["columns"]]
    rendered = render_to_string("core/components/table_view.html", {
        "columns": columns,
        "rows": [{"id": (params["page"]-1)*params["page_size"]+idx+1,
                  "cells": [{"column": name, "value": val, "is_numeric": isinstance(val, (int, float)) and not isinstance(val, bool)}
                            for name, val in zip(columns, row)]} for idx, row in enumerate(values)],
    }, request=request)
    return JsonResponse({"table": meta, "rows": values, "total_rows": total, "html": rendered,
                         "page": params["page"], "page_size": params["page_size"], "total_pages": pages})


def csv_cell(value):
    # Prevent spreadsheet formula injection; numeric database types remain numeric.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, str) and value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@api("GET")
def export_table(request, table):
    with query.connector() as db:
        meta, rows, total = db.browse(table, request.user.get_allowed_tables(), export=True, **browse_params(request))
    if total > settings.EXPORT_ROW_LIMIT or len(rows) > settings.EXPORT_ROW_LIMIT:
        return error(f"Export limited to {settings.EXPORT_ROW_LIMIT} rows. Narrow your filters.", 400)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="table-export.csv"'
    writer = csv.writer(response)
    writer.writerow([csv_cell(c["name"]) for c in meta["columns"]])
    writer.writerows([[csv_cell(v if isinstance(v, Number) else query.cell_value(v, preview=False)) for v in row] for row in rows])
    return response


@api("GET")
def health(request):
    database = "unconfigured" if not settings.BUSINESS_DB_URI else "offline"
    if settings.BUSINESS_DB_URI:
        try:
            with query.connector() as db:
                db.connect()
                database = "connected"
        except Exception:
            pass
    if getattr(settings, "DEMO_MODE", False):
        return JsonResponse({"database": database, "ai": "preset_demo", "model": settings.OLLAMA_MODEL})
    ai = "offline"
    try:
        response = requests.get(f"{settings.OLLAMA_URL}/api/tags", timeout=(2, 3))
        response.raise_for_status()
        names = {m.get("name") for m in response.json().get("models", [])}
        ai = "ready" if settings.OLLAMA_MODEL in names or f"{settings.OLLAMA_MODEL}:latest" in names else "model_missing"
    except Exception:
        pass
    return JsonResponse({"database": database, "ai": ai, "model": settings.OLLAMA_MODEL})


@api("GET")
def profile(request):
    return JsonResponse({"username": request.user.username, "employee_id": request.user.employee_id,
                         "roles": list(request.user.roles.values_list("name", flat=True)),
                         "allowed_tables": sorted(request.user.get_allowed_tables())})
