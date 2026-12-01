from typing import Any

from django.core.paginator import Paginator
from django.db.models import Q
from django.views.generic import DetailView

from apps.core.mixins import DashboardPermissionMixin
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team


class TeamDetailView(DashboardPermissionMixin, DetailView):
    model = Team
    template_name = "teams/team_detail.html"
    context_object_name = "team"
    permission_required = "teams.view_team"

    def get_queryset(self):
        return Team.objects.select_related("venue")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        team = self.object
        tab = self.request.GET.get("tab", "players")
        q = (self.request.GET.get("q") or "").strip()
        per_page = int(self.request.GET.get("per_page") or 20) if str(self.request.GET.get("per_page") or "").isdigit() else 20
        per_page = per_page if per_page in (10, 20, 25, 50, 100) else 20

        ctx.update({
            "tab": tab,
            "players_total": team.players.count(),
            "matches_total": Match.objects.filter(Q(home_team=team) | Q(away_team=team)).count(),
            "per_page_options": (10, 20, 25, 50, 100),
            "current_per_page": per_page,
            "positions": Player.PositionChoices.choices,
        })

        if tab == "matches":
            m_qs = (
                Match.objects.filter(Q(home_team=team) | Q(away_team=team))
                .select_related("league", "home_team", "away_team")
                .only(
                    "id", "kickoff_at", "status", "minute", "clock_display", "home_score", "away_score",
                    "league__id", "league__name", "league__name_ar",
                    "home_team__id", "home_team__name", "home_team__name_ar",
                    "away_team__id", "away_team__name", "away_team__name_ar",
                )
                .order_by("-kickoff_at")
            )
            status_f = (self.request.GET.get("status") or "").strip()
            if status_f:
                m_qs = m_qs.filter(status=status_f)
            if q:
                m_qs = m_qs.filter(
                    Q(home_team__name__icontains=q) | Q(home_team__name_ar__icontains=q)
                    | Q(away_team__name__icontains=q) | Q(away_team__name_ar__icontains=q)
                    | Q(league__name__icontains=q) | Q(league__name_ar__icontains=q)
                )
            page_obj = Paginator(m_qs, per_page).get_page(self.request.GET.get("page"))
            ctx.update({"matches": page_obj.object_list, "page_obj": page_obj, "is_paginated": page_obj.has_other_pages()})
        elif tab == "info":
            ctx["standings"] = team.standings.select_related("season__league").only(
                "id", "rank", "points", "season__id", "season__league__id", "season__league__name", "season__league__name_ar"
            )[:10]
        else:
            p_qs = team.players.only(
                "id", "team_id", "name", "name_ar", "position", "position_detail", "shirt_number", "nationality"
            ).order_by("position", "shirt_number", "name")
            pos_f = (self.request.GET.get("position") or "").strip()
            if pos_f:
                p_qs = p_qs.filter(position=pos_f)
            if q:
                p_qs = p_qs.filter(Q(name__icontains=q) | Q(name_ar__icontains=q) | Q(nationality__icontains=q))
            page_obj = Paginator(p_qs, per_page).get_page(self.request.GET.get("page"))
            ctx.update({"players": page_obj.object_list, "page_obj": page_obj, "is_paginated": page_obj.has_other_pages()})
        return ctx
