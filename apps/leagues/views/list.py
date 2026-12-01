from typing import Any

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views.generic import ListView, UpdateView

from apps.core.mixins import AuditedFormMixin, DashboardPermissionMixin, PerPageMixin
from apps.leagues.forms import LeagueForm
from apps.leagues.models import League
from apps.leagues.selectors.standings import get_leagues_overview
from apps.matches.models import Match

_CATEGORY_HEADERS: dict[str, tuple[str, str]] = {
    "first_tier": ("🏟️ الدوريات الممتازة", "بطولات الدرجة الأولى والممتاز المحلية حول العالم."),
    "second_tier": ("📊 الدرجة الثانية والأدنى", "دوريات الدرجة الثانية والثالثة والأقسام الأدنى."),
    "cup": ("🏆 الكؤوس المحلية والسوبر", "الكؤوس المحلية وبطولات السوبر الوطنية."),
    "continental": ("🌍 البطولات القارية للأندية", "دوري أبطال أوروبا وأفريقيا وآسيا والدوري الأوروبي والكونفيدرالية."),
    "national": ("🏳️ بطولات المنتخبات", "كأس العالم، أمم أوروبا، أمم أفريقيا، كأس آسيا ودوري الأمم."),
    "women": ("👩 كرة السيدات", "جميع الدوريات والكؤوس النسائية."),
    "youth": ("🌱 الشباب والناشئين", "بطولات الفئات السنية تحت 21 / 19 / 17 / 15."),
}


class LeagueListView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = League
    template_name = "leagues/league_list.html"
    context_object_name = "leagues"
    paginate_by = 20
    permission_required = "leagues.view_league"
    cups_only = False

    def get_queryset(self):
        qs = get_leagues_overview().order_by("-is_featured", "name")
        if self.cups_only:
            qs = qs.filter(category__in=[League.CategoryChoices.CUP, League.CategoryChoices.CONTINENTAL, League.CategoryChoices.NATIONAL])
        q = (self.request.GET.get("q") or "").strip()
        cat = (self.request.GET.get("category") or "").strip()
        region = (self.request.GET.get("region") or "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(name_ar__icontains=q)
                | Q(country_name__icontains=q)
                | Q(country__icontains=q)
            )
        if cat:
            qs = qs.filter(category=cat)
        if region:
            qs = qs.filter(country_name__iexact=region)
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        page_leagues = list(ctx.get("leagues") or [])
        lg_ids = [lg.pk for lg in page_leagues]
        if lg_ids:
            stats = (
                Match.objects.filter(league_id__in=lg_ids)
                .values("league_id")
                .annotate(m_cnt=Count("id"), t_cnt=Count("home_team_id", distinct=True))
            )
            stats_map = {r["league_id"]: (r["m_cnt"], r["t_cnt"]) for r in stats}
            for lg in page_leagues:
                m_cnt, t_cnt = stats_map.get(lg.pk, (0, 0))
                lg.matches_count = m_cnt
                lg.teams_count = t_cnt
            ctx["leagues"] = page_leagues

        active_cat = (self.request.GET.get("category") or "").strip()
        title, subtitle = _CATEGORY_HEADERS.get(
            active_cat,
            ("🏆 الكؤوس والبطولات", "البطولات القارية والكؤوس وبطولات المنتخبات.")
            if self.cups_only
            else ("🏆 البطولات والمسابقات", "جميع الدوريات والكؤوس والبطولات مصنّفة بوضوح وسرعة فائقة."),
        )
        regions = cache.get_or_set(
            "league_regions_list_v1",
            lambda: list(
                League.objects.exclude(country_name="")
                .values_list("country_name", flat=True)
                .distinct()
                .order_by("country_name")
            ),
            60,
        )
        ctx.update({
            "cups_only": self.cups_only,
            "categories": League.CategoryChoices.choices,
            "active_category": active_cat,
            "active_region": (self.request.GET.get("region") or "").strip(),
            "regions": regions,
            "page_heading": title,
            "page_subheading": subtitle,
        })
        return ctx


class CupsListView(LeagueListView):
    """Dedicated Cups, Continental & National tournaments view."""

    cups_only = True


class LeagueUpdateView(DashboardPermissionMixin, AuditedFormMixin, UpdateView):
    model = League
    form_class = LeagueForm
    template_name = "leagues/league_form.html"
    permission_required = "leagues.change_league"
    success_url = reverse_lazy("leagues:list")

    def form_valid(self, form):
        form.instance.is_manual = True
        messages.success(self.request, _("تم حفظ تعديلات البطولة بنجاح ✔"))
        return super().form_valid(form)
