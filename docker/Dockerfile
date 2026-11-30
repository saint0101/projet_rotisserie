# syntax=docker/dockerfile:1.7
# Image unique pour web, worker et beat (commande différente, voir entrypoint.sh).
# Cibles : `runtime` (test/prod, par défaut) et `dev` (compose local, hot reload).

# ------------------------------------------- CSS (Bootstrap 5 + charte, Sass)
FROM node:24-alpine AS css
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN mkdir -p /build/src/static/dist && npm run build

# ------------------------------------------------------------- Base Python
FROM python:3.12-slim AS python-base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src
# Bibliothèques système de WeasyPrint (PDF des justificatifs)
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
WORKDIR /app

# ------------------------------------------------------ Dépendances (prod)
FROM python-base AS builder
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra sentry --no-install-project

# ------------------------------------------------------------------- Dev
FROM python-base AS dev
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --extra sentry --no-install-project
COPY docker/entrypoint.sh /entrypoint.sh
ENV DJANGO_SETTINGS_MODULE=config.settings.dev
ENTRYPOINT ["/entrypoint.sh"]
CMD ["dev"]

# --------------------------------------------------------------- Runtime
FROM python-base AS runtime
ARG GIT_SHA=unknown
ENV DJANGO_SETTINGS_MODULE=config.settings.prod \
    GIT_SHA=${GIT_SHA}
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=builder /app/.venv /app/.venv
COPY src/ /app/src/
COPY --from=css /build/src/static/dist /app/src/static/dist
COPY docker/entrypoint.sh /entrypoint.sh
# collectstatic au build (valeurs factices : aucune connexion n'est ouverte)
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=sqlite://:memory: \
    python src/manage.py collectstatic --noinput \
 && mkdir -p /app/media \
 && chown -R app:app /app/media
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/', timeout=4)"
ENTRYPOINT ["/entrypoint.sh"]
CMD ["web"]
