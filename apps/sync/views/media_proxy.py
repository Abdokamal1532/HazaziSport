"""Cached local media proxy for SofaScore CDN images (prevents 403 and 1x1 blank PNGs)."""

from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.views import View

from apps.sync.providers.sofascore import ALLOWED_IMG_KINDS, cache_sofascore_image


class SofaScoreImageProxyView(View):
    """Serve SofaScore images from media/sofascore/ local cache, fetching once from img.sofascore.com."""

    def get(self, request: HttpRequest, kind: str, ext_id: str) -> HttpResponse:
        if kind not in ALLOWED_IMG_KINDS or not ext_id.isdigit():
            raise Http404("Invalid image resource")
        path = cache_sofascore_image(kind, ext_id)
        if not path or not path.exists():
            raise Http404("Image not available")
        resp = FileResponse(path.open("rb"), content_type="image/png")
        resp["Cache-Control"] = "public, max-age=604800"
        return resp
