from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import CreateView, UpdateView

from apps.core.mixins import DashboardPermissionMixin
from apps.players.forms import PlayerForm
from apps.players.models import Player
from apps.players.services.player_service import save_player_manual


class PlayerCreateView(DashboardPermissionMixin, CreateView):
    model = Player
    form_class = PlayerForm
    template_name = "players/player_form.html"
    permission_required = "players.add_player"
    success_url = reverse_lazy("players:list")

    def form_valid(self, form):
        instance = form.save(commit=False)
        instance.source = Player.SourceChoices.MANUAL
        save_player_manual(instance, uploaded_photo=form.cleaned_data.get("photo"), user=self.request.user)
        messages.success(self.request, _("تمت إضافة اللاعب وحفظ الصورة بصيغة WebP بنجاح."))
        return redirect(self.success_url)


class PlayerUpdateView(DashboardPermissionMixin, UpdateView):
    model = Player
    form_class = PlayerForm
    template_name = "players/player_form.html"
    permission_required = "players.change_player"
    success_url = reverse_lazy("players:list")

    def form_valid(self, form):
        instance = form.save(commit=False)
        uploaded = self.request.FILES.get("photo")
        save_player_manual(instance, uploaded_photo=uploaded, user=self.request.user)
        messages.success(self.request, _("تم تحديث بيانات اللاعب بنجاح."))
        return redirect(self.success_url)


class PlayerDeleteView(DashboardPermissionMixin, View):
    permission_required = "players.delete_player"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        player = get_object_or_404(Player, pk=pk)
        player.delete()
        messages.info(request, _("تم حذف اللاعب بنجاح."))
        return redirect("players:list")


class PlayerEnrichFromApiView(DashboardPermissionMixin, View):
    """Fetch real cutout/portrait photo & full verbatim API profile from TheSportsDB for one player."""

    permission_required = "players.change_player"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        from apps.sync.mappers.thesportsdb import map_players
        from apps.sync.matching.resolver import _enrich_player_fields
        from apps.sync.providers.base import ProviderError
        from apps.sync.providers.thesportsdb import TheSportsDBProvider

        player = get_object_or_404(Player, pk=pk)
        try:
            raw = TheSportsDBProvider().search_player(player.name)
        except ProviderError as exc:
            messages.error(request, f"تعذّر الاتصال بـ TheSportsDB: {exc.ui_message}")
            return redirect("players:detail", pk=player.pk)

        dtos = map_players(raw)
        soccer_dtos = [d for d in dtos if str(d.raw_api_data.get("strSport", "")).lower() in ("soccer", "")]
        chosen = soccer_dtos[0] if soccer_dtos else (dtos[0] if dtos else None)
        if not chosen:
            messages.warning(request, _("لم يتم العثور على سجل مطابق للاعب في TheSportsDB."))
            return redirect("players:detail", pk=player.pk)

        if not player.thesportsdb_id:
            player.thesportsdb_id = chosen.external_id
            player.save(update_fields=["thesportsdb_id", "updated_at"])
        provider = TheSportsDBProvider()
        full = provider.lookup_player(player.thesportsdb_id)
        full_dtos = map_players({"player": full.get("players") or []})
        _enrich_player_fields(player, full_dtos[0] if full_dtos else chosen)
        extras: dict[str, object] = {}
        for key, fetch, field in (
            ("honours", provider.lookup_honours, "honours"),
            ("former_teams", provider.lookup_former_teams, "formerteams"),
            ("milestones", provider.lookup_milestones, "milestones"),
            ("contracts", provider.lookup_contracts, "contracts"),
        ):
            try:
                rows = fetch(player.thesportsdb_id).get(field) or []
            except ProviderError:
                rows = []
            if rows:
                extras[key] = rows
        if extras:
            player.raw_api_data = {**(player.raw_api_data or {}), **extras}
            player.save(update_fields=["raw_api_data", "updated_at"])
        messages.success(
            request,
            _("تم جلب الصورة والبيانات الكاملة للاعب %(name)s من TheSportsDB بنجاح ✔") % {"name": player.name},
        )
        return redirect("players:detail", pk=player.pk)
