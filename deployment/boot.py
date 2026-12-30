"""Idempotent initialization for the dedicated demo Postgres instance."""
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote
import psycopg2
from psycopg2 import sql

def prepare():
    uri = os.environ["DATABASE_URL"]
    password = os.environ["DEMO_READER_PASSWORD"]
    role_name = "assistant_demo_reader"
    with psycopg2.connect(uri, connect_timeout=10) as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(915901)")
        cur.execute(Path(__file__).with_name("seed.sql").read_text())
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
        if cur.fetchone():
            cur.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD %s").format(sql.Identifier(role_name)), (password,))
        else:
            cur.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD %s").format(sql.Identifier(role_name)), (password,))
        cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role_name)))
        cur.execute(sql.SQL("GRANT SELECT ON public.customers, public.products, public.orders TO {}").format(sql.Identifier(role_name)))
    conn.close()
    parts = urlsplit(uri)
    netloc = f"{role_name}:{quote(password, safe='')}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    os.environ["BUSINESS_DB_URI"] = urlunsplit(parts._replace(netloc=netloc))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "deployment.settings")
    import django
    django.setup()
    from django.core.management import call_command
    from core.models import EmployeeUser, Role
    call_command("migrate", interactive=False)
    role, _ = Role.objects.update_or_create(name="Demo viewer", defaults={
        "description": "Read-only synthetic data", "permissions": {"allowed_tables": ["customers", "products", "orders"]}})
    user, _ = EmployeeUser.objects.get_or_create(username="demo", defaults={"employee_id": "DEMO-001"})
    secret = os.environ["DEMO_PASSWORD"]
    if not user.check_password(secret):
        user.set_password(secret)
    user.is_staff = user.is_superuser = False
    user.is_active = True
    user.save()
    user.roles.set([role])

if __name__ == "__main__":
    prepare()
    from deployment.smoke import verify
    verify()
    os.execvp("gunicorn", ["gunicorn", "ai_db_assistant.wsgi:application", "--bind", "0.0.0.0:" + os.getenv("PORT", "10000"), "--workers", "1", "--threads", "4", "--timeout", "120"])
