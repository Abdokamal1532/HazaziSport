"""Dashboard 'Fetch News Now' view & protected 5-minute Cron endpoint for Automated News Engine."""

from __future__ import annotations

import os

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from apps.core.mixins import DashboardPermissionMixin
from apps.editorial.news_importer import sync_yallashoot_news


class NewsFetchNowView(DashboardPermissionMixin, View):
    """Staff-only POST action triggered by 'جلب الأخبار الآن' button in Editorial dashboard."""

    permission_required = "editorial.add_article"

    def post(self, request: HttpRequest) -> HttpResponse:
        res = sync_yallashoot_news(initial_limit=5, max_pages=10)
        if res["published"] or res["drafts"]:
            messages.success(
                request,
                f"تم سحب {res['found']} خبر جديد — نُشر {res['published']} (بصياغة Gemini 3.8 Flash) "
                f"وحُفظ {res['drafts']} كمسودة.",
            )
        else:
            messages.info(request, "لا توجد أخبار جديدة منذ آخر تحديث — جميع الأخبار محدثة.")
        return redirect("editorial:news_list")


@csrf_exempt
@require_GET
def news_cron_api(request: HttpRequest) -> JsonResponse:
    """Protected 5-minute Cron endpoint: pulls EVERY new article since last saved source_url."""
    expected = os.environ.get("CRON_SECRET", "").strip()
    hdr = (request.META.get("HTTP_AUTHORIZATION") or "").replace("Bearer ", "").strip()
    provided = hdr or (request.GET.get("secret") or "").strip()
    if expected and provided != expected:
        return JsonResponse({"ok": False, "error": "Forbidden"}, status=403)
    if not expected and not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse({"ok": False, "error": "CRON_SECRET not configured"}, status=403)

    raw_max = request.GET.get("max", "0")
    max_articles = int(raw_max) if raw_max.isdigit() else 0
    print("[NEWS CRON API] Incoming 5-minute check request -> scanning Yalla Shoot...", flush=True)
    res = sync_yallashoot_news(
        max_articles=max_articles,
        initial_limit=5,
        max_pages=20,
        log=lambda m: print(m, flush=True),
    )
    print(
        f"[NEWS CRON API] Done: found={res['found']} | published={res['published']} | drafts={res['drafts']}",
        flush=True,
    )
    return JsonResponse({"ok": True, **res})
