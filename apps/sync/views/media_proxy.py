"""Neon DB-backed media proxy for SofaScore club/league/player logos (100% Vercel Serverless safe)."""

from contextlib import suppress

import httpx
from django.http import Http404, HttpRequest, HttpResponse
from django.views import View

from apps.core.models import StoredMediaFile
from apps.sync.providers.sofascore import ALLOWED_IMG_KINDS


class SofaScoreImageProxyView(View):
    """Serve SofaScore logos from Neon StoredMediaFile, fetching once from img.sofascore.com."""

    def get(self, request: HttpRequest, kind: str, ext_id: str) -> HttpResponse:
        if kind not in ALLOWED_IMG_KINDS or not ext_id.isdigit():
            raise Http404("Invalid image resource")
        key = f"sofascore/{kind}/{ext_id}.png"
        blob = StoredMediaFile.objects.only("data", "content_type").filter(name=key).first()
        if blob is not None:
            resp = HttpResponse(bytes(blob.data), content_type=blob.content_type or "image/png")
            resp["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp

        url = f"https://img.sofascore.com/api/v1/{kind}/{ext_id}/image"
        with suppress(Exception):
            r = httpx.get(url, timeout=8.0, follow_redirects=True)
            if r.status_code == 200 and len(r.content) > 200:
                raw = r.content
                ctype = r.headers.get("content-type", "image/png").split(";")[0].strip() or "image/png"
                with suppress(Exception):
                    StoredMediaFile.objects.update_or_create(
                        name=key, defaults={"content_type": ctype, "data": raw, "size": len(raw)}
                    )
                resp = HttpResponse(raw, content_type=ctype)
                resp["Cache-Control"] = "public, max-age=31536000, immutable"
                return resp

        raise Http404("Image not available")
