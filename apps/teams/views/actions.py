from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import CreateView, UpdateView

from apps.core.mixins import AuditedFormMixin, DashboardPermissionMixin
from apps.teams.forms import TeamForm, TeamMergeForm
from apps.teams.models import Team
from apps.teams.services.team_service import merge_teams, toggle_featured_team, update_team_manual


class TeamCreateView(DashboardPermissionMixin, AuditedFormMixin, CreateView):
    model = Team
    form_class = TeamForm
    template_name = "teams/team_form.html"
    permission_required = "teams.add_team"
    success_url = reverse_lazy("teams:list")

    def form_valid(self, form):
        color = form.cleaned_data.get("primary_color_hex")
        if color:
            form.instance.colors = [color]
        form.instance.source = Team.SourceChoices.MANUAL
        form.instance.is_manual = True
        messages.success(self.request, _("تمت إضافة الفريق بنجاح."))
        return super().form_valid(form)


class TeamUpdateView(DashboardPermissionMixin, UpdateView):
    model = Team
    form_class = TeamForm
    template_name = "teams/team_form.html"
    permission_required = "teams.change_team"
    success_url = reverse_lazy("teams:list")

    def form_valid(self, form):
        data = {k: v for k, v in form.cleaned_data.items() if k != "primary_color_hex"}
        if form.cleaned_data.get("primary_color_hex"):
            data["colors"] = [form.cleaned_data["primary_color_hex"]]
        update_team_manual(self.object, data, user=self.request.user)
        messages.success(self.request, _("تم حفظ تعديلات الفريق وقفل الحقول المعدّلة يدوياً."))
        return redirect(self.success_url)


class TeamDeleteView(DashboardPermissionMixin, View):
    permission_required = "teams.delete_team"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        team = get_object_or_404(Team, pk=pk)
        team.delete()
        messages.info(request, _("تم حذف الفريق بنجاح."))
        return redirect("teams:list")


class TeamToggleFeaturedView(DashboardPermissionMixin, View):
    permission_required = "teams.change_team"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        team = get_object_or_404(Team, pk=pk)
        toggle_featured_team(team, user=request.user)
        messages.success(request, _("تم تحديث حالة تثبيت الفريق."))
        return redirect(request.META.get("HTTP_REFERER") or "teams:list")


class TeamMergeView(DashboardPermissionMixin, View):
    permission_required = "teams.change_team"

    def post(self, request: HttpRequest) -> HttpResponse:
        form = TeamMergeForm(request.POST)
        if form.is_valid():
            merge_teams(form.cleaned_data["source_team"], form.cleaned_data["target_team"], user=request.user)
            messages.success(request, _("تم دمج الفريقين بنجاح ونقل جميع العلاقات والمعرّفات الخارجية."))
        else:
            messages.error(request, _("تعذّر دمج الفريقين؛ يرجى اختيار فريقين مختلفين."))
        return redirect("teams:list")


class TeamEnrichFromTheSportsDBView(DashboardPermissionMixin, View):
    """1-click button on Team Detail to fetch badge, jersey, venue & players with photos from TheSportsDB."""

    permission_required = "teams.change_team"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        from apps.teams.services.tsdb_enrich import enrich_team_from_thesportsdb

        team = get_object_or_404(Team, pk=pk)
        force_tsdb = request.POST.get("force_tsdb_players") == "1"
        ok, msg = enrich_team_from_thesportsdb(team, force_tsdb_players=force_tsdb)
        if ok:
            messages.success(request, msg)
        else:
            messages.warning(request, msg)
        return redirect("teams:detail", pk=team.pk)
