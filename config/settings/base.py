"""Réglages communs. Toute valeur sensible ou propre à un environnement vient
des variables d'environnement (voir .env.example) : aucun secret dans le dépôt."""

from pathlib import Path
from typing import Any

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # racine du projet (manage.py)

env = environ.Env()
if (BASE_DIR / ".env").exists():
    environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

# --------------------------------------------------------------------- Noyau
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
ENV_NAME = env("ENV_NAME", default="dev")  # dev | test | prod
# seed_demo / demo_totp (comptes au PIN connu, code 2FA affiché) : postes de développement
# seulement. Activé dans dev.py et test.py (pytest), jamais sur un serveur sauf choix explicite.
DEMO_COMMANDS_ALLOWED = env.bool("DEMO_COMMANDS_ALLOWED", default=False)
# Nombre de proxys de confiance devant l'application (Cloudflare + Nginx = 2). L'IP du client,
# notée dans l'audit, est l'entrée de X-Forwarded-For ajoutée par le plus lointain d'entre eux ;
# les entrées précédentes viennent du client et ne sont pas fiables. 0 = REMOTE_ADDR.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=0)

DJANGO_APPS = [
    "daphne",  # runserver ASGI en dev (doit précéder staticfiles)
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "channels",
    "rest_framework",
    "drf_spectacular",
    "django_celery_beat",
    "django_htmx",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.settings_app",
    "apps.audit",
    "apps.catalog",
    "apps.customers",
    "apps.orders",
    "apps.kitchen",
    "apps.delivery",
    "apps.payments",
    "apps.receipts",
    "apps.dashboard",
    "apps.exports",
    "apps.continuity",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.accounts.middleware.SessionIdleTimeoutMiddleware",  # après messages (avertit à l'expiration)
    "apps.accounts.middleware.WorkstationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "axes.middleware.AxesMiddleware",  # doit rester en dernier
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.app_context",
            ],
        },
    },
]

# ------------------------------------------------------------ Base de données
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# ------------------------------------------------------- Redis, cache, Channels
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # redis-py 8 coupe toute lecture après 5 s par défaut, la durée exacte de l'attente de
        # Channels (bzpopmin, brpop_timeout = 5 s) : sans marge, chaque WebSocket plante dès 5 s
        # sans message (« Connexion temps réel interrompue »). Délai de lecture : 30 s.
        "CONFIG": {
            "hosts": [{"address": REDIS_URL, "socket_timeout": 30, "socket_keepalive": True}]
        },
    }
}

# --------------------------------------------------------------------- Celery
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = "Africa/Abidjan"
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

# ------------------------------------------------------- Authentification
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# Durée de vie maximale du cookie ; l'expiration après inactivité est réglée par rôle
# dans les paramètres du gérant (SessionIdleTimeoutMiddleware, ENF-08).
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=14 * 3600)
SESSION_SAVE_EVERY_REQUEST = True
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"

# Backends : axes en premier (verrouillage), puis le PIN des postes partagés, puis le mot de passe.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "apps.accounts.backends.PinBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# Verrouillage après 5 échecs (PIN ou mot de passe), par compte : les postes sont partagés,
# l'adresse IP ne distingue pas les personnes. Déverrouillage par le gérant (T-08).
AXES_FAILURE_LIMIT = 5
AXES_LOCKOUT_PARAMETERS = ["username"]
AXES_COOLOFF_TIME = None
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_CALLABLE = "apps.accounts.views.locked_out"
AXES_VERBOSE = False
# axes.W006 recommande d'inclure l'IP : volontairement non, tous les postes du restaurant
# partagent la même IP ; verrouiller par IP bloquerait toute l'équipe pour l'erreur d'une personne.
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

# Double authentification du gérant (TOTP, T-08)
OTP_TOTP_ISSUER = "Tasty Roasty"
ADMIN_REQUIRES_OTP = env.bool("ADMIN_REQUIRES_OTP", default=True)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# ----------------------------------------------------------- Langue et heure
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français")]
TIME_ZONE = "Africa/Abidjan"
USE_I18N = True
USE_TZ = True

# ------------------------------------------------------- Statiques et médias
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = env.path("MEDIA_ROOT", default=str(BASE_DIR / "media"))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # photos du catalogue

# ---------------------------------------------------------------------- E-mail
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=25)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Tasty Roasty <no-reply@localhost>")

# ------------------------------------------------------------------------ API
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Tasty Roasty · API",
    "DESCRIPTION": "API du back-office de La Rôtisserie (lot 1).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "OrderStatusEnum": "apps.orders.models.OrderStatus",
        "FulfillmentEnum": "apps.orders.models.Fulfillment",
        # Même liste pour « method » (paiements) et « payment_method » (commandes)
        "PaymentMethodEnum": "apps.payments.models.PaymentMethod",
    },
}
# Swagger sur /api/docs/ : dev et test uniquement.
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=False)

# ----------------------------------------------------------------------- Logs
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
        "json": {"()": "apps.core.logging.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": env("LOG_FORMAT", default="plain"),
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}

# Sauvegardes (T-61, ENF-14) : dossier partagé avec le service « backup » ; vide = non suivi.
BACKUP_DIR = env("BACKUP_DIR", default="")
BACKUP_MAX_AGE_HOURS = env.int("BACKUP_MAX_AGE_HOURS", default=2)  # RPO 1 h + marge
