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
    """Refresh full player profile & cached portrait photo directly from SofaScore."""

    permission_required = "players.change_player"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        from apps.sync.mappings.positions import map_country_iso, map_position
        from apps.sync.providers.base import ProviderError
        from apps.sync.providers.sofascore import SofaScoreProvider, cache_sofascore_image
        from apps.sync.tasks.sofascore_bootstrap import _ar, _ts_to_date

        player = get_object_or_404(Player, pk=pk)
        if not player.sofascore_id or not str(player.sofascore_id).isdigit():
            messages.warning(request, _("اللاعب غير مرتبط بمعرّف SofaScore بعد — شغّل الجلب الشامل أولاً."))
            return redirect("players:detail", pk=player.pk)

        pid = int(player.sofascore_id)
        try:
            raw = SofaScoreProvider().fetch_player(pid)
        except ProviderError as exc:
            messages.error(request, f"تعذّر الاتصال بـ SofaScore: {exc.ui_message}")
            return redirect("players:detail", pk=player.pk)

        p = raw.get("player") or {}
        if not p:
            messages.warning(request, _("لم تُرجع SofaScore تفاصيل إضافية لهذا اللاعب."))
            return redirect("players:detail", pk=player.pk)

        cache_sofascore_image("player", pid)
        mv_raw = p.get("proposedMarketValueRaw") or {}
        mv_val = mv_raw.get("value") or p.get("proposedMarketValue")
        inj = p.get("injury") or {}
        jersey = str(p.get("jerseyNumber") or p.get("shirtNumber") or "")
        player.name = str(p.get("name") or player.name)[:160]
        player.name_ar = _ar(p)[:160] or player.name_ar
        player.short_name = str(p.get("shortName") or player.short_name)[:80]
        player.position = map_position(str(p.get("position") or "")) or player.position
        player.positions_detailed = list(p.get("positionsDetailed") or player.positions_detailed or [])
        player.shirt_number = int(jersey) if jersey.isdigit() else player.shirt_number
        player.height = f"{p['height']} cm" if p.get("height") else player.height
        player.preferred_foot = str(p.get("preferredFoot") or player.preferred_foot)[:32]
        player.birth_date = _ts_to_date(p.get("dateOfBirthTimestamp")) or player.birth_date
        player.nationality = map_country_iso(str((p.get("country") or {}).get("alpha2") or "")) or player.nationality
        player.market_value = int(mv_val) if mv_val is not None else player.market_value
        player.market_value_currency = str(mv_raw.get("currency") or "EUR")[:8] if mv_val else player.market_value_currency
        player.contract_until = _ts_to_date(p.get("contractUntilTimestamp")) or player.contract_until
        player.injury_reason = str(inj.get("reason") or "")[:160]
        player.injury_status = str(inj.get("status") or "")[:60]
        player.injury_expected_return = _ts_to_date(inj.get("endDateTimestamp"))
        player.thumb = f"/dashboard/sync/sofa-img/player/{pid}/"
        player.raw_api_data = p
        player.save()
        messages.success(
            request,
            _("تم تحديث صورة وبيانات اللاعب %(name)s من SofaScore بنجاح ✔") % {"name": player.name},
        )
        return redirect("players:detail", pk=player.pk)
