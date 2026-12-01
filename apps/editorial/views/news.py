"""News list, Rich Editor (create/edit), bulk actions, delete & CSV export views."""

import csv
import json
from typing import Any

from django.contrib import messages
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.core.mixins import DashboardPermissionMixin, PerPageMixin
from apps.editorial.forms import ArticleForm
from apps.editorial.models import Article, MediaAsset
from apps.editorial.services import bulk_articles_action, save_article_with_revision
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team


class NewsListView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = Article
    template_name = "editorial/news_list.html"
    context_object_name = "articles"
    paginate_by = 20
    permission_required = "editorial.view_article"

    def get_queryset(self):
        qs = Article.objects.select_related("created_by", "league").only(
            "id", "title", "slug", "category", "status", "published_at", "homepage_until",
            "is_breaking", "is_pinned", "views_count", "reading_time_minutes", "created_at",
            "created_by__id", "created_by__username", "created_by__first_name", "created_by__last_name",
            "league__id", "league__name", "league__name_ar",
        )
        q = (self.request.GET.get("q") or "").strip()
        cat = (self.request.GET.get("category") or "").strip()
        st = (self.request.GET.get("status") or "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(subtitle__icontains=q) | Q(tags__icontains=q))
        if cat:
            qs = qs.filter(category=cat)
        if st == "breaking":
            qs = qs.filter(is_breaking=True)
        elif st == "pinned":
            qs = qs.filter(is_pinned=True)
        elif st:
            qs = qs.filter(status=st)
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = Article.CategoryChoices.choices
        ctx["statuses"] = Article.StatusChoices.choices
        return ctx


def _picked_labels_from_post(post_data) -> dict[str, str]:
    picked: dict[str, str] = {}
    for key, model in (("league", League), ("team", Team), ("player", Player)):
        val = (post_data.get(key) or "").strip()
        if val.isdigit():
            obj = model.objects.only("id", "name", "name_ar").filter(pk=int(val)).first()
            if obj:
                picked[key] = obj.name_ar or obj.name
    m_val = (post_data.get("match") or "").strip()
    if m_val.isdigit():
        m = Match.objects.select_related("home_team", "away_team").filter(pk=int(m_val)).first()
        if m:
            picked["match"] = f"{m.home_team.name_ar or m.home_team.name} × {m.away_team.name_ar or m.away_team.name}"
    cm_val = (post_data.get("cover_media") or "").strip()
    if cm_val.isdigit():
        cm = MediaAsset.objects.only("id", "title").filter(pk=int(cm_val)).first()
        if cm:
            picked["cover_media"] = cm.title
    return picked


def _editor_hydration_context(article: Article | None, request: HttpRequest | None = None) -> dict[str, Any]:
    if request and request.method == "POST":
        return {
            "initial_blocks_json": request.POST.get("blocks_json") or "[]",
            "initial_gallery_json": request.POST.get("gallery_json") or "[]",
            "picked": _picked_labels_from_post(request.POST),
        }
    if not article or not article.pk:
        return {"initial_blocks_json": "[]", "initial_gallery_json": "[]", "picked": {}}
    blocks = article.blocks or []
    if not blocks and article.body:
        blocks = [{"type": "paragraph", "text": p.strip()} for p in article.body.split("\n\n") if p.strip()]
    match_label = ""
    if article.match_id and article.match:
        h = article.match.home_team.name_ar or article.match.home_team.name
        a = article.match.away_team.name_ar or article.match.away_team.name
        match_label = f"{h} × {a}"
    return {
        "initial_blocks_json": json.dumps(blocks, ensure_ascii=False),
        "initial_gallery_json": json.dumps(article.gallery or [], ensure_ascii=False),
        "picked": {
            "league": (article.league.name_ar or article.league.name) if article.league_id else "",
            "team": (article.team.name_ar or article.team.name) if article.team_id else "",
            "player": (article.player.name_ar or article.player.name) if article.player_id else "",
            "match": match_label,
            "cover_media": article.cover_media.title if article.cover_media_id else "",
        },
    }


class NewsCreateView(DashboardPermissionMixin, CreateView):
    model = Article
    form_class = ArticleForm
    template_name = "editorial/news_editor.html"
    permission_required = "editorial.add_article"
    success_url = reverse_lazy("editorial:news_list")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(_editor_hydration_context(None, self.request))
        return ctx

    def form_valid(self, form):
        article = form.save(commit=False)
        save_article_with_revision(article, user=self.request.user)
        messages.success(self.request, _("تم حفظ ونشر الخبر بنجاح ✔"))
        return redirect(self.success_url)


class NewsUpdateView(DashboardPermissionMixin, UpdateView):
    model = Article
    form_class = ArticleForm
    template_name = "editorial/news_editor.html"
    permission_required = "editorial.change_article"
    success_url = reverse_lazy("editorial:news_list")

    def get_queryset(self):
        return Article.objects.select_related(
            "league", "team", "player", "cover_media", "match__home_team", "match__away_team"
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["revisions"] = self.object.revisions.all()[:8]
        ctx.update(_editor_hydration_context(self.object, self.request))
        return ctx

    def form_valid(self, form):
        article = form.save(commit=False)
        save_article_with_revision(article, user=self.request.user)
        messages.success(self.request, _("تم تحديث الخبر وحفظ نسخة في السجل ✔"))
        return redirect(self.success_url)


class NewsDeleteView(DashboardPermissionMixin, View):
    permission_required = "editorial.delete_article"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(Article, pk=pk).delete()
        messages.info(request, _("تم حذف الخبر بنجاح."))
        return redirect("editorial:news_list")


class NewsBulkActionView(DashboardPermissionMixin, View):
    permission_required = "editorial.change_article"

    def post(self, request: HttpRequest) -> HttpResponse:
        ids = [int(i) for i in request.POST.getlist("article_ids") if i.isdigit()]
        action = request.POST.get("action", "")
        if ids and action:
            n = bulk_articles_action(ids, action)
            messages.success(request, _("تم تنفيذ الإجراء على %(n)d خبر بنجاح ✔") % {"n": n})
        return redirect("editorial:news_list")


class NewsExportCsvView(DashboardPermissionMixin, View):
    permission_required = "editorial.view_article"

    def get(self, request: HttpRequest) -> HttpResponse:
        resp = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        resp["Content-Disposition"] = 'attachment; filename="hazazi_news.csv"'
        writer = csv.writer(resp)
        writer.writerow(["ID", "العنوان", "التصنيف", "الحالة", "عاجل", "مثبت", "المشاهدات", "تاريخ النشر"])
        for a in Article.objects.only("id", "title", "category", "status", "is_breaking", "is_pinned", "views_count", "published_at")[:1000]:
            writer.writerow([a.pk, a.title, a.get_category_display(), a.get_status_display(), a.is_breaking, a.is_pinned, a.views_count, a.published_at or ""])
        return resp
