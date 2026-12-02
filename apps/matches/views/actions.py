from django.contrib import messages
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import UpdateView

from apps.core.mixins import DashboardPermissionMixin
from apps.matches.forms import MatchForm
from apps.matches.models import Match
from apps.matches.services.match_service import (
    bulk_action,
    create_match,
    unlock_match_for_api,
    update_match_manual,
)


class MatchCreateView(DashboardPermissionMixin, View):
    permission_required = "matches.add_match"

    def post(self, request: HttpRequest) -> HttpResponse:
        form = MatchForm(request.POST)
        if form.is_valid():
            create_match(form.cleaned_data, user=request.user)
            messages.success(request, _("تمت إضافة المباراة يدوياً بنجاح."))
        else:
            messages.error(request, _("تعذّرت إضافة المباراة؛ يرجى التحقق من الحقول."))
        return redirect("matches:list")


class MatchUpdateView(DashboardPermissionMixin, UpdateView):
    model = Match
    form_class = MatchForm
    template_name = "matches/match_form.html"
    permission_required = "matches.change_match"
    success_url = reverse_lazy("matches:list")

    def form_valid(self, form):
        update_match_manual(self.object, form.cleaned_data, user=self.request.user)
        messages.success(self.request, _("تم حفظ تعديل المباراة وقفل الحقول المعدّلة يدوياً 🔒."))
        return redirect(self.success_url)


class MatchDeleteView(DashboardPermissionMixin, View):
    permission_required = "matches.delete_match"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_object_or_404(Match, pk=pk)
        match.delete()
        cache.delete(f"portal:match_detail_v2:{pk}")
        messages.info(request, _("تم حذف المباراة بنجاح."))
        return redirect("matches:list")


class MatchBulkActionView(DashboardPermissionMixin, View):
    permission_required = "matches.change_match"

    def post(self, request: HttpRequest) -> HttpResponse:
        ids = [int(i) for i in request.POST.getlist("match_ids") if i.isdigit()]
        action = request.POST.get("action", "")
        if ids and action:
            affected = bulk_action(ids, action)
            messages.success(request, _("تم تنفيذ الإجراء الجماعي على %(count)d مباراة.") % {"count": affected})
        return redirect("matches:list")


class MatchUnlockApiView(DashboardPermissionMixin, View):
    permission_required = "matches.change_match"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_object_or_404(Match, pk=pk)
        unlock_match_for_api(match, user=request.user)
        messages.info(request, _("تم فك القفل اليدوي — أصبح الـ API المرجع لهذه المباراة."))
        return redirect(request.META.get("HTTP_REFERER") or "matches:list")
