"""Tests automatisés (pytest) : PostgreSQL réel, Redis optionnel."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-insecure")
os.environ.setdefault("DATABASE_URL", "postgres://rotisserie:rotisserie@localhost:5432/rotisserie")

from .base import *

DEBUG = False
ENV_NAME = "test"
ALLOWED_HOSTS = ["testserver", "localhost"]
API_DOCS_ENABLED = True
DEMO_COMMANDS_ALLOWED = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
STORAGES["staticfiles"] = {
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
}

# WhiteNoise sert les statiques collectés en prod ; ici runserver/le client de test suffisent.
MIDDLEWARE = [m for m in MIDDLEWARE if m != "whitenoise.middleware.WhiteNoiseMiddleware"]

# Axes : pas de cache partagé entre tests (handler base de données, remis à zéro par la transaction).

# Fichiers envoyés pendant les tests (photos) : dossier temporaire, jamais media/ du projet.
import tempfile  # noqa: E402

MEDIA_ROOT = tempfile.mkdtemp(prefix="rotisserie-test-media-")
