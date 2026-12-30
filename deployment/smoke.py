"""Non-destructive readiness test using actual Django routes and demo PostgreSQL."""
import json
import os
from django.db import transaction
from django.test import Client
from django.conf import settings

def verify():
    host = settings.ALLOWED_HOSTS[0]
    origin = "https://" + host
    client = Client(enforce_csrf_checks=True, HTTP_HOST=host)

    def check(condition, label):
        if not condition:
            raise RuntimeError("Demo smoke check failed: " + label)

    def post(path, data):
        return client.post(path, json.dumps(data), content_type="application/json", secure=True,
                           HTTP_ORIGIN=origin, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)

    # Account, sessions, chat history and audit writes are rolled back even when a check fails.
    with transaction.atomic():
        try:
            check(client.get("/login/", secure=True).status_code == 200, "login page")
            response = client.post("/login/", {
                "username": "demo", "password": os.environ["DEMO_PASSWORD"],
                "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
            }, secure=True, HTTP_ORIGIN=origin)
            check(response.status_code == 302, "demo login")
            for path in ("/chat/", "/database/", "/settings/"):
                check(client.get(path, secure=True).status_code == 200, path)
            status = client.get("/api/health/", secure=True).json()
            check(status["database"] == "connected" and status["ai"] == "preset_demo", "provider readiness")
            tables = client.get("/api/database/tables/", secure=True).json()
            check({t["name"] for t in tables["tables"]} == {"customers", "products", "orders"}, "allowed tables")
            rows = client.get("/api/database/tables/customers/rows/", secure=True).json()
            check(rows["total_rows"] >= 6, "table rows")
            check(client.get("/api/database/tables/customers/export/", secure=True).status_code == 200, "CSV export")
            check(client.get("/api/database/tables/core_employeeuser/rows/", secure=True).status_code == 403, "forbidden table")
            response = post("/api/chats/send/", {"message": "Show customers"})
            check(response.status_code == 201 and response.json()["query_status"] == 200, "chat SQL execution")
            data = response.json()
            check(data["messages"][1]["database_result"]["row_count"] >= 6, "chat SQL rows")
            chat_id, message_id = data["chat"]["id"], data["messages"][1]["id"]
            check(post(f"/api/messages/{message_id}/feedback/", {"feedback": "up"}).status_code == 200, "feedback")
            check(client.get(f"/api/chats/{chat_id}/", secure=True).status_code == 200, "chat history")
        finally:
            transaction.set_rollback(True)
    print("Demo smoke passed: login, CSRF, pages, PostgreSQL, role denial, query, history, feedback, CSV; test writes rolled back.", flush=True)
