"""Développement local (docker compose ou uv run)."""

import os

# Valeurs par défaut non sensibles pour démarrer sans .env.
os.environ.setdefault("DJANGO_SECRET_KEY", "dev-insecure-change-me")
os.environ.setdefault("DATABASE_URL", "postgres://rotisserie:rotisserie@localhost:5432/rotisserie")

from .base import *

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=True)
DEMO_COMMANDS_ALLOWED = env.bool("DEMO_COMMANDS_ALLOWED", default=True)

# Mailpit (compose) : SMTP 1025, interface web sur :8025
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=1025)

STORAGES["staticfiles"] = {
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
}

# WhiteNoise sert les statiques collectés en prod ; ici runserver/le client de test suffisent.
MIDDLEWARE = [m for m in MIDDLEWARE if m != "whitenoise.middleware.WhiteNoiseMiddleware"]
