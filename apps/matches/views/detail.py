from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views import View
from django.views.generic import DetailView, ListView

from apps.core.mixins import DashboardPermissionMixin
from apps.matches.models import Match
from apps.matches.selectors.match_detail import (
    get_events,
    get_lineup_changes,
    get_lineups,
    get_match_header,
)
from apps.matches.selectors.match_list import filter_matches
from apps.sync.services.live_pulse import refresh_single_match_live


class MatchSelectView(DashboardPermissionMixin, ListView):
    """Match picker screen at /dashboard/match-details/ showing live & upcoming matches."""

    model = Match
    template_name = "matches/match_select.html"
    context_object_name = "matches"
    paginate_by = 20
    permission_required = "matches.view_match"

    def get_queryset(self):
        return filter_matches(self.request.GET)


class MatchDetailView(DashboardPermissionMixin, DetailView):
    model = Match
    template_name = "matches/match_detail.html"
    context_object_name = "match"
    permission_required = "matches.view_match"

    def get_object(self, queryset=None) -> Match:
        return get_match_header(self.kwargs["pk"])

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        match = self.object
        tab = self.request.GET.get("tab", "overview")
        ctx["tab"] = tab
        if tab == "lineups":
            ctx["lineups"] = get_lineups(match)
            ctx["lineup_side"] = self.request.GET.get("side", "home")
        elif tab == "changes":
            ctx["changes"] = get_lineup_changes(match)
        elif tab == "events":
            ctx["events"] = get_events(match)
        return ctx


class MatchLiveRefreshView(DashboardPermissionMixin, View):
    """Refresh live score, goals, substitutions, lineups & stats for one match on demand or every 60s."""

    permission_required = "matches.view_match"

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_match_header(pk)
        res = refresh_single_match_live(match)
        return JsonResponse({"ok": True, **res})

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_match_header(pk)
        res = refresh_single_match_live(match)
        if any(res.values()):
            messages.success(
                request,
                f"تم تحديث المباراة حيّاً ✔ (التشكيلة: {res['lineups']} · الأحداث/الأهداف: {res['events']} · الإحصائيات: {res['stats']})",
            )
        else:
            messages.info(request, "لا تتوفر تحديثات جديدة من المزوّد لهذه المباراة حالياً.")
        return redirect(request.META.get("HTTP_REFERER") or f"/dashboard/match-details/{pk}/")
