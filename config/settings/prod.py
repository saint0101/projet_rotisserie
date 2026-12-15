"""Production et environnement de test serveur (ENV_NAME=test|prod).

Derrière Cloudflare → Nginx → Gunicorn/Uvicorn. Toutes les valeurs viennent
de l'environnement ; DJANGO_SECRET_KEY et DATABASE_URL sont obligatoires.
"""

from .base import *

DEBUG = False
ENV_NAME = env("ENV_NAME", default="prod")
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=False)
DEMO_COMMANDS_ALLOWED = False  # comptes de démo au PIN connu : jamais sur un serveur exposé
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=2)  # Cloudflare → Nginx
# Sonde HEALTHCHECK du conteneur (Host: 127.0.0.1) ; le trafic public passe par Nginx.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "localhost", "127.0.0.1"]

# --- HTTPS (TLS terminé par Cloudflare/Nginx)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True

# --- Logs JSON sur stdout
LOGGING["handlers"]["console"]["formatter"] = env("LOG_FORMAT", default="json")

# --- Sentry (optionnel)
SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=ENV_NAME,
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.0),
        send_default_pii=False,
    )
