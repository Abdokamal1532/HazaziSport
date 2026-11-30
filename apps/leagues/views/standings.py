from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.forms import ManualStandingEditForm
from apps.leagues.models import League, Standing
from apps.leagues.selectors.standings import get_current_season, get_season_standings
from apps.leagues.services.standing_service import manual_update_standing, toggle_league_active


class LeagueStandingsView(DashboardPermissionMixin, DetailView):
    model = League
    template_name = "leagues/standings.html"
    context_object_name = "league"
    permission_required = "leagues.view_league"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        season = get_current_season(self.object)
        ctx["season"] = season
        ctx["standings"] = get_season_standings(season)
        ctx["tab"] = self.request.GET.get("tab", "standings")
        ctx["matches"] = (
            self.object.matches.select_related("home_team", "away_team").order_by("-kickoff_at")[:20]
            if hasattr(self.object, "matches")
            else []
        )
        return ctx


class LeagueToggleActiveView(DashboardPermissionMixin, View):
    permission_required = "leagues.change_league"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        league = get_object_or_404(League, pk=pk)
        toggle_league_active(league, user=request.user)
        messages.success(request, _("تم تحديث حالة تفعيل الدوري."))
        return redirect("leagues:list")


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
