"""Render the actual Django templates for the DOM integration tests."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ai_db_assistant.settings")
import django
django.setup()

from django.template.loader import render_to_string
from django.test import RequestFactory
from core.models import EmployeeUser

path = Path(sys.argv[1])
request = RequestFactory().get("/")
request.user = EmployeeUser(username="employee")
for name, active in [("chat", "chat"), ("database_viewer", "database"), ("settings", "settings")]:
    (path / (name + ".html")).write_text(render_to_string("core/" + name + ".html", {"active_page": active, "database_error": {"type":"database_offline","title":"Unavailable","description":"Retry","retry_id":"retry-database"}}, request=request), encoding="utf-8")
meta = {"name": "customers", "columns": [{"name": "name", "type": "text"}, {"name": "id", "type": "integer"}], "primary_key": ["id"]}
rows = [["Alice", 1], ["<img src=x onerror=alert(1)>", 2]]
cells = [{"id": i + 1, "cells": [{"column": col, "value": val} for col, val in zip(["name", "id"], row)]} for i, row in enumerate(rows)]
table = render_to_string("core/components/table_view.html", {"columns": ["name", "id"], "rows": cells})
result = {"id": 2, "table_name": "customers", "execution_time_ms": 20, "row_count": 2, "column_count": 2,
          "query_type": "SELECT", "columns": ["name", "id"], "rows": cells, "generated_sql": "SELECT name,id FROM public.customers"}
message = render_to_string("core/components/chat_message.html", {"message": {"id": 2, "role": "assistant", "content": "Found 2 matching rows", "database_result": result}}, request=request)
(path / "data.json").write_text(json.dumps({"table": meta, "rows": rows, "html": table, "message_html": message}), encoding="utf-8")
