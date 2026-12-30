"""Isolated Render demo settings; local development settings remain unchanged."""
from ai_db_assistant.settings import *
from urllib.parse import urlsplit, unquote

DEBUG = False
if not os.environ.get("DJANGO_SECRET_KEY"):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required")
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if host:
    ALLOWED_HOSTS = [host]
    CSRF_TRUSTED_ORIGINS = ["https://" + host]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
db = urlsplit(os.environ["DATABASE_URL"])
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": unquote(db.path.lstrip("/")),
    "USER": unquote(db.username or ""),
    "PASSWORD": unquote(db.password or ""),
    "HOST": db.hostname,
    "PORT": db.port or 5432,
    "OPTIONS": {"options": "-c search_path=assistant_app", "connect_timeout": 5},
    "CONN_MAX_AGE": 0,
}}
DEMO_MODE = True
OLLAMA_MODEL = "Preset SQL demo (no LLM)"
