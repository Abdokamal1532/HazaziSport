from typing import Any

from django.views.generic import ListView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.models import League
from apps.leagues.selectors.standings import get_leagues_overview


class LeagueListView(DashboardPermissionMixin, ListView):
    model = League
    template_name = "leagues/league_list.html"
    context_object_name = "leagues"
    permission_required = "leagues.view_league"

    def get_queryset(self):
        qs = get_leagues_overview()
        cat = (self.request.GET.get("category") or "").strip()
        if cat:
            qs = qs.filter(category=cat)
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = League.CategoryChoices.choices
        ctx["active_category"] = (self.request.GET.get("category") or "").strip()
        return ctx
