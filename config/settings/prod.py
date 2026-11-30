"""Production settings for Hazazi Sport (Vercel & PostgreSQL ready)."""

import importlib.util
import os

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, MIDDLEWARE, env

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

# Serve /static/ cleanly in production (including Vercel Serverless) via WhiteNoise
if importlib.util.find_spec("whitenoise") is not None:
    MIDDLEWARE = [
        MIDDLEWARE[0],
        "whitenoise.middleware.WhiteNoiseMiddleware",
        *MIDDLEWARE[1:],
    ]
    WHITENOISE_USE_FINDERS = True
