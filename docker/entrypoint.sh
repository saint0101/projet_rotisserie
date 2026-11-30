#!/bin/sh
# Rôle du conteneur : web | worker | beat | migrate | dev | <commande libre>
set -eu
cd /app

case "${1:-web}" in
  web)
    exec gunicorn config.asgi:application \
      --chdir /app/src \
      --worker-class uvicorn.workers.UvicornWorker \
      --workers "${WEB_CONCURRENCY:-3}" \
      --bind 0.0.0.0:8000 \
      --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" \
      --graceful-timeout 30 --timeout 60 \
      --access-logfile -
    ;;
  worker)
    exec celery --workdir /app/src -A config worker --loglevel "${LOG_LEVEL:-INFO}" --concurrency "${CELERY_CONCURRENCY:-2}"
    ;;
  beat)
    exec celery --workdir /app/src -A config beat --loglevel "${LOG_LEVEL:-INFO}"
    ;;
  migrate)
    exec python src/manage.py migrate --noinput
    ;;
  dev)
    python src/manage.py migrate --noinput
    exec python src/manage.py runserver 0.0.0.0:8000
    ;;
  *)
    exec "$@"
    ;;
esac
