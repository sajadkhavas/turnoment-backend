# Used only by the isolated, loopback-only server preview.
from .production import *  # noqa: F403

SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_NAME = "tournomatch_center_preview_session"
CSRF_COOKIE_NAME = "tournomatch_center_preview_csrf"

SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_DOMAIN = None
CACHES["default"]["KEY_PREFIX"] = "center-preview-" + DATABASES["default"]["NAME"]  # noqa: F405
