"""Production settings for Hazazi Sport (Vercel SQLite & PostgreSQL ready)."""

import importlib.util
import os
import shutil
from pathlib import Path

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, BASE_DIR, DATABASES, MIDDLEWARE, env

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Allow Vercel deployment domains automatically alongside DJANGO_ALLOWED_HOSTS
for host in (".vercel.app", ".now.sh", os.environ.get("VERCEL_URL", "")):
    if host and host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(host)

CSRF_TRUSTED_ORIGINS = [
    "https://*.vercel.app",
    *env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[]),
]

# On Vercel Serverless (/var/task is read-only), copy bundled db.sqlite3 to writable /tmp with 0666 mode
if os.environ.get("VERCEL") and DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    src_db = BASE_DIR / "db.sqlite3"
    tmp_db = Path("/tmp/db.sqlite3")
    if src_db.exists() and not tmp_db.exists():
        shutil.copyfile(src_db, tmp_db)
    if tmp_db.exists():
        os.chmod(tmp_db, 0o666)
    DATABASES["default"]["NAME"] = str(tmp_db)
    # Keep login sessions valid across Vercel serverless containers without DB session writes
    SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"

# Serve /static/ cleanly in production (including Vercel Serverless) via WhiteNoise
if importlib.util.find_spec("whitenoise") is not None:
    MIDDLEWARE = [
        MIDDLEWARE[0],
        "whitenoise.middleware.WhiteNoiseMiddleware",
        *MIDDLEWARE[1:],
    ]
    WHITENOISE_USE_FINDERS = True
