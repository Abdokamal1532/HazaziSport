"""Phase 11 views: Favorites (localStorage API), Static Legal Pages, robots.txt & sitemap.xml."""

from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.editorial.models import Article
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.portal.context_processors import COMPETITION_GROUPS_META
from apps.teams.models import Team

_STATIC_PAGES: dict[str, dict[str, Any]] = {
    "about": {
        "title": "من نحن — هزازي سبورت",
        "heading": "⚽ من نحن",
        "subtitle": "منصة رياضية عربية شاملة لمتابعة نتائج المباريات المباشرة والأخبار الحصرية.",
        "paragraphs": [
            "هزازي سبورت هي منصة رياضية رقمية متخصصة في تغطية كرة القدم العربية والعالمية لحظة بلحظة، بدءاً من الدوريات الخمس الكبرى ودوري أبطال أوروبا وأفريقيا وآسيا وصولاً إلى الدوريات العربية والكؤوس المحلية وبطولات المنتخبات.",
            "نوفّر للزائر تجربة سريعة وموثوقة تشمل النتائج المباشرة، التشكيلات الرسمية، الإحصائيات التفصيلية، جداول الترتيب، والمواجهات المباشرة، إلى جانب تغطية تحريرية احترافية ومستمرة على مدار الساعة.",
        ],
    },
    "privacy": {
        "title": "سياسة الخصوصية — هزازي سبورت",
        "heading": "🔒 سياسة الخصوصية",
        "subtitle": "نحترم خصوصية زوارنا ونوضح بشفافية كيفية التعامل مع ملفات تعريف الارتباط والإعلانات.",
        "paragraphs": [
            "لا يطلب موقع هزازي سبورت إنشاء حساب أو جمع بيانات شخصية لتصفح المباريات والأخبار. يتم حفظ اختيارات المفضلة والمظهر (ليلي/نهاري) محلياً داخل متصفحك (localStorage) فقط.",
            "يستخدم الموقع شبكات إعلانية معتمدة مثل Google AdSense و Adsterra لعرض إعلانات ملائمة لدعم استمرار الخدمة مجاناً. قد تستخدم هذه الشبكات ملفات تعريف الارتباط (Cookies) لتحسين جودة الإعلانات المعروضة.",
            "يمكنك التحكم في ملفات تعريف الارتباط أو تعطيلها في أي وقت من إعدادات متصفحك. للاستفسار حول الخصوصية يمكنك التواصل معنا عبر صفحة اتصل بنا.",
        ],
    },
    "terms": {
        "title": "شروط الاستخدام — هزازي سبورت",
        "heading": "📜 شروط الاستخدام",
        "subtitle": "الشروط والأحكام المنظمة لاستخدام موقع وخدمات هزازي سبورت.",
        "paragraphs": [
            "باستخدامك لموقع هزازي سبورت فإنك توافق على الالتزام بشروط الاستخدام المعمول بها وعدم إساءة استخدام المحتوى أو محاولة تعطيل خدمات الموقع.",
            "جميع المقالات والتقارير والتحليلات المنشورة محفوظة لهزازي سبورت، كما أن جميع بيانات المباريات والنتائج تُقدّم لأغراض المتابعة الإخبارية والرياضية فقط.",
        ],
    },
    "contact": {
        "title": "اتصل بنا — هزازي سبورت",
        "heading": "✉️ اتصل بنا",
        "subtitle": "يسعدنا تواصلك معنا للمقترحات، الإعلانات، أو الشراكات الإعلامية.",
        "paragraphs": [
            "للتواصل مع فريق التحرير أو الإعلانات والرعاية أو الدعم الفني، يمكنك مراسلتنا مباشرة وسنرد عليك في أقرب وقت ممكن.",
        ],
        "show_form": True,
    },
}


def _parse_int_ids(raw: str) -> list[int]:
    return [int(x) for x in (raw or "").split(",") if x.strip().isdigit()][:30]


class PortalFavoritesView(TemplateView):
    template_name = "portal/favorites.html"


class PortalFavoritesApiView(View):
    """Hydrate localStorage favorite teams, leagues & matches in 1 lightweight JSON request."""

    def get(self, request: HttpRequest) -> JsonResponse:
        team_ids = _parse_int_ids(request.GET.get("teams", ""))
        league_ids = _parse_int_ids(request.GET.get("leagues", ""))
        match_ids = _parse_int_ids(request.GET.get("matches", ""))
        player_ids = _parse_int_ids(request.GET.get("players", ""))

        teams = (
            [
                {"id": t.pk, "name": t.name_ar or t.name, "country": t.country, "url": reverse("portal:team_detail", args=[t.pk])}
                for t in Team.objects.filter(pk__in=team_ids).only("id", "name", "name_ar", "country")
            ]
            if team_ids
            else []
        )
        leagues = (
            [
                {"id": lg.pk, "name": lg.name_ar or lg.name, "country": lg.country, "url": reverse("portal:league_detail", args=[lg.slug])}
                for lg in League.objects.filter(pk__in=league_ids).only("id", "name", "name_ar", "slug", "country")
            ]
            if league_ids
            else []
        )
        matches = (
            [
                {
                    "id": m.pk,
                    "home": m.home_team.name_ar or m.home_team.name,
                    "away": m.away_team.name_ar or m.away_team.name,
                    "score": f"{m.home_score} - {m.away_score}" if m.home_score is not None else m.kickoff_at.strftime("%H:%M"),
                    "clock": m.clock_badge_text,
                    "url": reverse("portal:match_detail", args=[m.pk]),
                }
                for m in Match.objects.filter(pk__in=match_ids, is_hidden=False)
                .select_related("home_team", "away_team")
                .only("id", "status", "kickoff_at", "minute", "clock_display", "home_score", "away_score", "home_team__name", "home_team__name_ar", "away_team__name", "away_team__name_ar")
            ]
            if match_ids
            else []
        )
        players = (
            [
                {
                    "id": p.pk,
                    "name": p.name_ar or p.name,
                    "avatar": p.avatar_url,
                    "team": (p.team.name_ar or p.team.name) if p.team else "",
                    "url": reverse("portal:player_detail", args=[p.pk]),
                }
                for p in Player.objects.filter(pk__in=player_ids)
                .select_related("team")
                .only("id", "name", "name_ar", "sofascore_id", "photo", "thumb", "cutout_url", "team__name", "team__name_ar")
            ]
            if player_ids
            else []
        )
        return JsonResponse({"ok": True, "teams": teams, "leagues": leagues, "matches": matches, "players": players})


class PortalStaticPageView(TemplateView):
    template_name = "portal/static_page.html"
    page_key: str = "about"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["page_cfg"] = _STATIC_PAGES.get(self.page_key, _STATIC_PAGES["about"])
        ctx["sent"] = self.request.GET.get("sent") == "1"
        return ctx


class PortalRobotsTxtView(View):
    def get(self, request: HttpRequest) -> HttpResponse:
        sitemap_url = request.build_absolute_uri(reverse("portal:sitemap_xml"))
        body = f"User-agent: *\nAllow: /\nDisallow: /dashboard/\nDisallow: /django-admin/\nDisallow: /accounts/\n\nSitemap: {sitemap_url}\n"
        return HttpResponse(body, content_type="text/plain; charset=utf-8")


class PortalSitemapXmlView(View):
    def get(self, request: HttpRequest) -> HttpResponse:
        cached = cache.get("portal:sitemap_xml_v1")
        if cached is not None:
            return HttpResponse(cached, content_type="application/xml; charset=utf-8")

        urls: list[str] = [
            request.build_absolute_uri(reverse("portal:home")),
            request.build_absolute_uri(reverse("portal:matches")),
            request.build_absolute_uri(reverse("portal:competitions")),
            request.build_absolute_uri(reverse("portal:news_list")),
            request.build_absolute_uri(reverse("portal:about")),
            request.build_absolute_uri(reverse("portal:privacy")),
            request.build_absolute_uri(reverse("portal:terms")),
            request.build_absolute_uri(reverse("portal:contact")),
        ]
        for code, _, _ in COMPETITION_GROUPS_META:
            urls.append(request.build_absolute_uri(reverse("portal:competitions_category", args=[code])))
        for slug in League.objects.values_list("slug", flat=True)[:60]:
            urls.append(request.build_absolute_uri(reverse("portal:league_detail", args=[slug])))
        now = timezone.now()
        for slug in (
            Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
            .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
            .order_by("-published_at")
            .values_list("slug", flat=True)[:100]
        ):
            urls.append(request.build_absolute_uri(reverse("portal:article_detail", args=[slug])))

        entries = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
        xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
        cache.set("portal:sitemap_xml_v1", xml, 600)
        return HttpResponse(xml, content_type="application/xml; charset=utf-8")


class PortalEnrichApiView(View):
    """Non-blocking background AJAX endpoint to enrich missing match/team data after page render."""

    def get(self, request: HttpRequest, kind: str, pk: int) -> JsonResponse:
        from apps.players.models import Player
        from apps.portal.on_demand import maybe_enrich_match, maybe_enrich_team

        if kind == "match":
            match = Match.objects.filter(pk=pk, is_hidden=False).first()
            if not match:
                return JsonResponse({"updated": False})
            updated = maybe_enrich_match(match)
            if updated:
                cache.delete(f"portal:match_detail_v2:{pk}")
            return JsonResponse({"updated": updated})

        if kind == "team":
            team = Team.objects.filter(pk=pk).first()
            if not team:
                return JsonResponse({"updated": False})
            p_count = Player.objects.filter(team_id=team.pk).count()
            updated = maybe_enrich_team(team, p_count)
            if updated:
                cache.delete(f"portal:team_v2:{pk}")
            return JsonResponse({"updated": updated})

        if kind == "player":
            from apps.portal.player_enrich import maybe_enrich_player

            player = Player.objects.filter(pk=pk).first()
            if not player:
                return JsonResponse({"updated": False})
            updated = maybe_enrich_player(player)
            if updated:
                cache.delete(f"portal:player_v2:{pk}")
            return JsonResponse({"updated": updated})

        return JsonResponse({"updated": False}, status=400)
