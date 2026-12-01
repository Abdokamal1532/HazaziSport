"""Global Django Database Media Storage backend (stores ALL uploads directly in Neon PostgreSQL)."""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.http import Http404, HttpRequest, HttpResponse
from django.utils.deconstruct import deconstructible
from django.views import View

from apps.core.models import StoredMediaFile


def _normalize_key(name: str) -> str:
    return (name or "").replace("\\", "/").lstrip("/")


@deconstructible
class DatabaseMediaStorage(Storage):
    """Persist every ImageField / FileField upload directly in StoredMediaFile (Neon DB)."""

    def _open(self, name: str, mode: str = "rb") -> ContentFile:
        key = _normalize_key(name)
        try:
            blob = StoredMediaFile.objects.only("data").get(name=key)
        except StoredMediaFile.DoesNotExist as exc:
            raise FileNotFoundError(key) from exc
        return ContentFile(bytes(blob.data), name=key)

    def _save(self, name: str, content) -> str:
        key = _normalize_key(name)
        if hasattr(content, "seek"):
            content.seek(0)
        raw = content.read()
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        ctype = getattr(content, "content_type", None) or mimetypes.guess_type(key)[0] or "application/octet-stream"
        StoredMediaFile.objects.update_or_create(
            name=key,
            defaults={"content_type": ctype, "data": raw, "size": len(raw)},
        )
        return key

    def exists(self, name: str) -> bool:
        return StoredMediaFile.objects.filter(name=_normalize_key(name)).exists()

    def delete(self, name: str) -> None:
        StoredMediaFile.objects.filter(name=_normalize_key(name)).delete()

    def size(self, name: str) -> int:
        row = StoredMediaFile.objects.only("size").filter(name=_normalize_key(name)).first()
        return row.size if row else 0

    def url(self, name: str) -> str:
        key = _normalize_key(name)
        base = (settings.MEDIA_URL or "/media/").rstrip("/")
        return f"{base}/{key}"


class StoredMediaServeView(View):
    """Serve database-backed media files with 1-year CDN/browser cache (works on Vercel & locally)."""

    def get(self, request: HttpRequest, path: str) -> HttpResponse:
        key = _normalize_key(path)
        blob = StoredMediaFile.objects.only("data", "content_type").filter(name=key).first()
        if blob is not None:
            resp = HttpResponse(bytes(blob.data), content_type=blob.content_type or "application/octet-stream")
            resp["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp

        # Safe fallback to local disk if present during dev
        local_path = Path(settings.MEDIA_ROOT) / key
        if local_path.is_file():
            ctype = mimetypes.guess_type(str(local_path))[0] or "application/octet-stream"
            resp = HttpResponse(local_path.read_bytes(), content_type=ctype)
            resp["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp

        raise Http404("Media file not found")
