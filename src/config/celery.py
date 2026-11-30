"""Application Celery : tâches de fond (PDF, sauvegardes) et planification (celery-beat)."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("rotisserie")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
