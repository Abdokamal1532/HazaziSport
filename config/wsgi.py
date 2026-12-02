"""WSGI config for Hazazi Sport with PEP 3333 UTF-8 PATH_INFO fix for Vercel Arabic URLs."""

import os
from urllib.parse import unquote_to_bytes

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
_django_app = get_wsgi_application()


def application(environ, start_response):
    """Unquote percent-encoded UTF-8 PATH_INFO passed by Vercel's Python WSGI bridge."""
    path = environ.get("PATH_INFO", "")
    if "%" in path:
        raw = unquote_to_bytes(path)
        # Handle occasional double-encoding (%25D8%25A7...) from edge rewrites
        if b"%" in raw:
            raw = unquote_to_bytes(raw.decode("iso-8859-1"))
        environ["PATH_INFO"] = raw.decode("iso-8859-1")
    return _django_app(environ, start_response)


app = application
