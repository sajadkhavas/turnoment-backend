import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def csv_env(name: str, default: str = "") -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


SERVICE_NAME = "turnoment-backend"
API_VERSION = "v1"
FRONTEND_BASELINE_SHA = os.getenv(
    "FRONTEND_BASELINE_SHA", "8d5736d788235e3e99765a5332f79f0cba861482"
)

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-only-change-me")
DEBUG = False
ALLOWED_HOSTS = csv_env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = csv_env("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "apps.moderation.admin_site.PlatformAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.postgres",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.accounts.apps.AccountsConfig",
    "apps.core.apps.CoreConfig",
    "apps.audit.apps.AuditConfig",
    "apps.gaming_centers.apps.GamingCentersConfig",
    "apps.gaming_resources.apps.GamingResourcesConfig",
    "apps.tournaments.apps.TournamentsConfig",
    "apps.teams.apps.TeamsConfig",
    "apps.achievements.apps.AchievementsConfig",
    "apps.challenges.apps.ChallengesConfig",
    "apps.notifications.apps.NotificationsConfig",
    "apps.moderation.apps.ModerationConfig",
    "apps.matches.apps.MatchesConfig",
    "apps.results.apps.ResultsConfig",
    "apps.disputes.apps.DisputesConfig",
    "apps.rankings.apps.RankingsConfig",
    "apps.rivalries.apps.RivalriesConfig",
    "apps.registrations.apps.RegistrationsConfig",
    "apps.checkins.apps.CheckinsConfig",
    "apps.brackets.apps.BracketsConfig",
    "apps.games.apps.GamesConfig",
    "apps.rulesets.apps.RulesetsConfig",
    "apps.system.apps.SystemConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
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
            ],
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "turnoment"),
        "USER": os.getenv("DB_USER", "turnoment"),
        "PASSWORD": os.getenv("DB_PASSWORD", "turnoment"),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": True,
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SESSION_COOKIE_NAME = "turnoment_sessionid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_NAME = "turnoment_csrftoken"
CSRF_COOKIE_SAMESITE = "Lax"

OTP_SENDER_BACKEND = os.getenv(
    "OTP_SENDER_BACKEND",
    "apps.accounts.otp.DisabledOtpSender",
)
KAVENEGAR_API_KEY = os.getenv("KAVENEGAR_API_KEY", "")
KAVENEGAR_VERIFY_TEMPLATE = os.getenv("KAVENEGAR_VERIFY_TEMPLATE", "")
KAVENEGAR_API_KEY = os.getenv("KAVENEGAR_API_KEY", "")
KAVENEGAR_VERIFY_TEMPLATE = os.getenv("KAVENEGAR_VERIFY_TEMPLATE", "")
OTP_CODE_TTL_SECONDS = int(os.getenv("OTP_CODE_TTL_SECONDS", "300"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
OTP_REQUEST_WINDOW_SECONDS = int(os.getenv("OTP_REQUEST_WINDOW_SECONDS", "900"))
OTP_MAX_REQUESTS_PER_WINDOW = int(os.getenv("OTP_MAX_REQUESTS_PER_WINDOW", "5"))
OTP_MAX_VERIFY_ATTEMPTS = int(os.getenv("OTP_MAX_VERIFY_ATTEMPTS", "5"))

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/1")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/2")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/3")
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 270

# B99 ratings are durable, non-financial projections. Never schedule work at
# import time without an explicit operator opt-in and running Celery beat/worker.
# A single beat instance must be deployed; the task also uses a PostgreSQL lock.
B99_ENABLE_RANKING_DRAIN = os.getenv("B99_ENABLE_RANKING_DRAIN", "0") == "1"
CELERY_BEAT_SCHEDULE = (
    {
        "b99-drain-finalized-match-ratings": {
            "task": "apps.rankings.drain_verified_b08",
            "schedule": 60.0,
            "kwargs": {"limit": 100},
        }
    }
    if B99_ENABLE_RANKING_DRAIN else {}
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}


PUSH_VAPID_PUBLIC_KEY = os.getenv("PUSH_VAPID_PUBLIC_KEY", "")
PUSH_VAPID_PRIVATE_KEY = os.getenv("PUSH_VAPID_PRIVATE_KEY", "")
PUSH_VAPID_SUBJECT = os.getenv("PUSH_VAPID_SUBJECT", "")
PUSH_ALLOWED_HOSTS = csv_env(
    "PUSH_ALLOWED_HOSTS",
    "fcm.googleapis.com,updates.push.services.mozilla.com,web.push.apple.com",
)
NOTIFICATION_SMS_BACKEND = os.getenv(
    "NOTIFICATION_SMS_BACKEND", "apps.notifications.delivery.DisabledSmsSender",
)

# Explicit bank destination/instructions; never fabricate a merchant or account.
ORGANIZER_PAYMENT_INSTRUCTIONS = os.getenv("ORGANIZER_PAYMENT_INSTRUCTIONS", "")
