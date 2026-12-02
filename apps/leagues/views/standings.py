from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.forms import ManualStandingEditForm
from apps.leagues.models import League, Standing
from apps.leagues.selectors.standings import (
    enrich_standings_with_form,
    get_current_season,
    get_season_standings,
)
from apps.leagues.services.standing_service import manual_update_standing, toggle_league_active
from apps.players.models import Player
from apps.teams.models import Team


class LeagueStandingsView(DashboardPermissionMixin, DetailView):
    model = League
    template_name = "leagues/standings.html"
    context_object_name = "league"
    permission_required = "leagues.view_league"

    def get_queryset(self):
        return League.objects.only("id", "name", "name_ar", "country", "country_name", "category", "logo_url")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        league = self.object
        season = get_current_season(league)
        tab = self.request.GET.get("tab", "standings")
        q = (self.request.GET.get("q") or "").strip()
        status_f = (self.request.GET.get("status") or "").strip()
        raw_pp = str(self.request.GET.get("per_page") or "")
        per_page = int(raw_pp) if raw_pp.isdigit() and int(raw_pp) in (10, 20, 25, 50, 100) else 20

        ctx.update({
            "season": season,
            "tab": tab,
            "per_page_options": (10, 20, 25, 50, 100),
            "current_per_page": per_page,
        })

        if tab == "clubs":
            team_ids = set(season.standings.values_list("team_id", flat=True)) if season else set()
            if not team_ids:
                team_ids = set(league.matches.values_list("home_team_id", flat=True).distinct()[:120])
            clubs_qs = (
                Team.objects.filter(pk__in=team_ids)
                .select_related("venue")
                .only(
                    "id", "name", "name_ar", "short_name", "coach_name", "coach_name_ar",
                    "country", "colors", "logo_url", "venue__id", "venue__name",
                )
                .order_by("name")
            )
            if q:
                clubs_qs = clubs_qs.filter(Q(name__icontains=q) | Q(name_ar__icontains=q) | Q(coach_name__icontains=q))
            page_obj = Paginator(clubs_qs, per_page).get_page(self.request.GET.get("page"))
            clubs = list(page_obj.object_list)
            p_counts = dict(
                Player.objects.filter(team_id__in=[c.pk for c in clubs]).values_list("team_id").annotate(c=Count("id"))
            )
            for c in clubs:
                c.players_count = p_counts.get(c.pk, 0)
            ctx.update({"clubs": clubs, "page_obj": page_obj, "is_paginated": page_obj.has_other_pages()})
        elif tab == "matches":
            m_qs = (
                league.matches.select_related("home_team", "away_team")
                .only(
                    "id", "league_id", "kickoff_at", "status", "minute", "clock_display", "home_score", "away_score",
                    "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
                    "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
                )
                .order_by("-kickoff_at")
            )
            if q:
                m_qs = m_qs.filter(
                    Q(home_team__name__icontains=q) | Q(home_team__name_ar__icontains=q)
                    | Q(away_team__name__icontains=q) | Q(away_team__name_ar__icontains=q)
                )
            if status_f:
                m_qs = m_qs.filter(status=status_f)
            page_obj = Paginator(m_qs, per_page).get_page(self.request.GET.get("page"))
            ctx.update({"matches": page_obj.object_list, "page_obj": page_obj, "is_paginated": page_obj.has_other_pages()})
        else:
            rows = list(get_season_standings(season))
            ctx["standings"] = rows
            ctx["standings_summary"] = enrich_standings_with_form(league, rows)
        return ctx


class LeagueToggleActiveView(DashboardPermissionMixin, View):
    permission_required = "leagues.change_league"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        league = get_object_or_404(League, pk=pk)
        toggle_league_active(league, user=request.user)
        messages.success(request, _("تم تحديث حالة تفعيل الدوري."))
        return redirect(request.META.get("HTTP_REFERER") or "leagues:list")


class StandingManualEditView(DashboardPermissionMixin, View):
    permission_required = "leagues.change_standing"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        standing = get_object_or_404(Standing.objects.select_related("season__league"), pk=pk)
        form = ManualStandingEditForm(request.POST)
        if form.is_valid():
            manual_update_standing(
                standing,
                points=form.cleaned_data["points"],
                goal_diff=form.cleaned_data["goal_diff"],
                reason=form.cleaned_data["reason"],
                user=request.user,
            )
            messages.success(request, _("تم تعديل الترتيب يدوياً وتسجيل السبب وإعادة الترتيب."))
        else:
            messages.error(request, _("يرجى إدخال سبب التعديل وقيم صحيحة."))
        return redirect("leagues:standings", pk=standing.season.league_id)
