from django.utils import timezone
from django.db.models import Q
from datetime import timedelta
from uuid import uuid4
from core.models import Message, Conversation
from . import query


def visible_metadata(message, allowed):
    metadata = message.result_metadata
    return bool(metadata) and set(metadata.get("tables", [])) <= allowed


def serialize(message, allowed, live_result=None):
    has_metadata = visible_metadata(message, allowed)
    restricted = bool(message.result_metadata) and not has_metadata
    result = None
    if has_metadata:
        result = dict(live_result if live_result is not None else message.result_metadata)
        result["id"] = message.id
        result["table_name"] = ", ".join(result["tables"])
        result["historical"] = live_result is None
        # Templates use ordered cells and preserve duplicate column names.
        result["rows"] = [
            {"id": idx + 1, "cells": [{"column": col, "value": value} for col, value in zip(result["columns"], row)]}
            for idx, row in enumerate(result.get("rows", []))
        ]
    content = message.content
    if restricted:
        content = "Results are no longer available under your current permissions."
    elif has_metadata and live_result and live_result["row_count"] == 1 and not live_result["truncated"]:
        # Present small scalar/aggregate answers directly, without persisting business values.
        cells = list(zip(live_result["columns"], live_result["rows"][0]))
        if len(cells) <= 8:
            content = "Result: " + "; ".join(f"{name}: {str(value)[:250] if value is not None else 'NULL'}" for name, value in cells)
    return {
        "id": message.id, "role": message.role, "content": content,
        "timestamp": timezone.localtime(message.timestamp).strftime("%b %d, %H:%M"),
        "status": "restricted" if restricted else message.status, "feedback": message.feedback,
        "database_result": result, "restricted": restricted,
    }


def history_context(conversation, allowed, before_id):
    messages = list(conversation.messages.filter(id__lt=before_id).order_by("-id")[:12])
    context = []
    for message in reversed(messages):
        if message.role == Message.USER:
            context.append({"role": "user", "content": message.content[:4000]})
        elif visible_metadata(message, allowed):
            context.append({"role": "assistant", "sql": message.result_metadata.get("generated_sql", "")[:8000]})
    return context


def respond(conversation, prompt_message):
    user = conversation.user
    allowed = user.get_allowed_tables()
    context = history_context(conversation, allowed, prompt_message.id)
    result, audit, error, code = query.execute(user, prompt_message.content, context)
    metadata = {k: v for k, v in result.items() if k != "rows"} if result else {}
    message = Message.objects.create(
        conversation=conversation, role=Message.ASSISTANT, reply_to=prompt_message,
        content=query.answer(result) if result else error, status="success" if result else "error",
        audit=audit, result_metadata=metadata,
    )
    conversation.save(update_fields=["updated_at"])
    return message, result, code


def claim(conversation):
    """Prevent overlapping turns across tabs without holding a DB transaction during inference."""
    now = timezone.now()
    token = str(uuid4())
    updated = Conversation.objects.filter(pk=conversation.pk).filter(
        Q(processing_until__isnull=True) | Q(processing_until__lt=now)
    ).update(processing_until=now + timedelta(minutes=10), processing_token=token)
    return token if updated else None


def release(conversation, token):
    Conversation.objects.filter(pk=conversation.pk, processing_token=token).update(
        processing_until=None, processing_token="")
