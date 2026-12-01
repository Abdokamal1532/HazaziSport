"""Media Library views: Drag-and-drop WebP multi-upload, folder filter, usage warning & delete."""

from pathlib import Path
from typing import Any

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import ListView

from apps.core.mixins import DashboardPermissionMixin, PerPageMixin
from apps.editorial.forms import MediaUploadForm
from apps.editorial.models import MediaAsset
from apps.editorial.services import save_media_asset


class MediaLibraryView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = MediaAsset
    template_name = "editorial/media_list.html"
    context_object_name = "assets"
    paginate_by = 20
    permission_required = "editorial.view_mediaasset"

    def get_queryset(self):
        qs = MediaAsset.objects.annotate(
            used_articles=Count("articles", distinct=True),
            used_ads=Count("ads", distinct=True),
        )
        q = (self.request.GET.get("q") or "").strip()
        folder = (self.request.GET.get("folder") or "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(tags__icontains=q) | Q(alt_text__icontains=q))
        if folder:
            qs = qs.filter(folder=folder)
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["folders"] = MediaAsset.FolderChoices.choices
        ctx["upload_form"] = MediaUploadForm()
        return ctx


class MediaUploadView(DashboardPermissionMixin, View):
    permission_required = "editorial.add_mediaasset"

    def post(self, request: HttpRequest) -> HttpResponse:
        files = request.FILES.getlist("files") or ([request.FILES["file"]] if "file" in request.FILES else [])
        if not files:
            messages.error(request, _("يرجى اختيار صورة واحدة على الأقل للرفع."))
            return redirect("editorial:media_list")

        folder = request.POST.get("folder") or MediaAsset.FolderChoices.NEWS
        to_webp = request.POST.get("to_webp", "1") != "0"
        alt_text = (request.POST.get("alt_text") or "").strip()
        credit = (request.POST.get("copyright_text") or "").strip()
        tags = (request.POST.get("tags") or "").strip()
        custom_title = (request.POST.get("title") or "").strip()

        saved_n = 0
        for f in files:
            title = custom_title if (custom_title and len(files) == 1) else Path(f.name).stem[:160]
            asset = MediaAsset(
                title=title, folder=folder, alt_text=alt_text or title, copyright_text=credit, tags=tags
            )
            save_media_asset(asset, f, user=request.user, to_webp=to_webp)
            saved_n += 1
        messages.success(request, _("تم رفع وضغط %(n)d صورة بنجاح ✔") % {"n": saved_n})
        return redirect("editorial:media_list")


class MediaDeleteView(DashboardPermissionMixin, View):
    permission_required = "editorial.delete_mediaasset"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        asset = get_object_or_404(MediaAsset, pk=pk)
        asset.delete()
        messages.info(request, _("تم حذف الملف من مكتبة الوسائط."))
        return redirect("editorial:media_list")
