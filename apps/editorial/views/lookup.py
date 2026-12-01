"""Ultra-fast 10-item infinite-scroll lookup API & inline WebP upload API for Editorial."""

from pathlib import Path
from typing import Any

from django.db.models import Q
from django.http import HttpRequest, JsonResponse
from django.views import View

from apps.core.mixins import DashboardPermissionMixin
from apps.editorial.models import MediaAsset
from apps.editorial.services import save_media_asset
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team

PAGE_SIZE = 10


def _paginate_slice(qs, page: int) -> tuple[list[Any], bool]:
    offset = max(0, (page - 1) * PAGE_SIZE)
    rows = list(qs[offset : offset + PAGE_SIZE + 1])
    has_more = len(rows) > PAGE_SIZE
    return rows[:PAGE_SIZE], has_more


def _lookup_leagues(q: str, page: int) -> tuple[list[dict], bool]:
    qs = League.objects.all()
    if q:
        qs = qs.filter(Q(name_ar__icontains=q) | Q(name__icontains=q) | Q(country__icontains=q))
    rows, has_more = _paginate_slice(qs.order_by("name").values("id", "name", "name_ar", "country"), page)
    items = [
        {"id": r["id"], "label": r["name_ar"] or r["name"], "sub": r["country"] or r["name"], "icon": "🏆"}
        for r in rows
    ]
    return items, has_more


def _lookup_teams(q: str, page: int) -> tuple[list[dict], bool]:
    qs = Team.objects.all()
    if q:
        qs = qs.filter(Q(name_ar__icontains=q) | Q(name__icontains=q) | Q(country__icontains=q))
    rows, has_more = _paginate_slice(qs.order_by("name").values("id", "name", "name_ar", "country"), page)
    items = [
        {"id": r["id"], "label": r["name_ar"] or r["name"], "sub": r["country"] or r["name"], "icon": "🛡️"}
        for r in rows
    ]
    return items, has_more


def _lookup_players(q: str, page: int) -> tuple[list[dict], bool]:
    qs = Player.objects.all()
    if q:
        qs = qs.filter(
            Q(name_ar__icontains=q)
            | Q(name__icontains=q)
            | Q(team__name_ar__icontains=q)
            | Q(team__name__icontains=q)
        )
    rows, has_more = _paginate_slice(
        qs.order_by("name").values("id", "name", "name_ar", "position", "team__name_ar", "team__name"),
        page,
    )
    items = []
    for r in rows:
        team_name = r["team__name_ar"] or r["team__name"] or ""
        pos = r["position"] or ""
        sub = " · ".join(p for p in (team_name, pos) if p) or r["name"]
        items.append({"id": r["id"], "label": r["name_ar"] or r["name"], "sub": sub, "icon": "⚽"})
    return items, has_more


def _lookup_matches(q: str, page: int) -> tuple[list[dict], bool]:
    qs = Match.objects.all()
    if q:
        qs = qs.filter(
            Q(home_team__name_ar__icontains=q)
            | Q(home_team__name__icontains=q)
            | Q(away_team__name_ar__icontains=q)
            | Q(away_team__name__icontains=q)
            | Q(league__name_ar__icontains=q)
            | Q(league__name__icontains=q)
        )
    rows, has_more = _paginate_slice(
        qs.order_by("-kickoff_at").values(
            "id", "kickoff_at", "home_score", "away_score",
            "home_team__name_ar", "home_team__name",
            "away_team__name_ar", "away_team__name",
            "league__name_ar", "league__name",
        ),
        page,
    )
    items = []
    for r in rows:
        h = r["home_team__name_ar"] or r["home_team__name"] or "—"
        a = r["away_team__name_ar"] or r["away_team__name"] or "—"
        lg = r["league__name_ar"] or r["league__name"] or ""
        dt = r["kickoff_at"].strftime("%Y-%m-%d %H:%M") if r["kickoff_at"] else ""
        score = f" ({r['home_score']}-{r['away_score']})" if r["home_score"] is not None else ""
        items.append({"id": r["id"], "label": f"{h} × {a}{score}", "sub": f"{lg} · {dt}".strip(" ·"), "icon": "🏟️"})
    return items, has_more


def _lookup_media(q: str, page: int) -> tuple[list[dict], bool]:
    qs = MediaAsset.objects.only("id", "title", "file", "folder", "width", "height")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(tags__icontains=q) | Q(alt_text__icontains=q))
    rows, has_more = _paginate_slice(qs.order_by("-created_at"), page)
    items = [
        {
            "id": m.pk,
            "label": m.title,
            "sub": f"{m.width}×{m.height}" if m.width else m.folder,
            "thumb": m.file.url if m.file else "",
            "icon": "🖼️",
        }
        for m in rows
    ]
    return items, has_more


_HANDLERS = {
    "league": _lookup_leagues,
    "team": _lookup_teams,
    "player": _lookup_players,
    "match": _lookup_matches,
    "media": _lookup_media,
}


class EditorialLookupApiView(DashboardPermissionMixin, View):
    """Return 10 items per page with instant search & infinite scroll (no COUNT(*) overhead)."""

    permission_required = "editorial.view_article"

    def get(self, request: HttpRequest, kind: str) -> JsonResponse:
        handler = _HANDLERS.get(kind)
        if not handler:
            return JsonResponse({"ok": False, "error": "Unsupported lookup kind"}, status=400)
        q = (request.GET.get("q") or "").strip()
        try:
            page = max(1, int(request.GET.get("page") or 1))
        except ValueError:
            page = 1
        items, has_more = handler(q, page)
        return JsonResponse({"ok": True, "kind": kind, "page": page, "has_more": has_more, "items": items})


class EditorialInlineUploadApiView(DashboardPermissionMixin, View):
    """Instant drag-and-drop WebP upload for article image blocks & galleries."""

    permission_required = "editorial.add_mediaasset"

    def post(self, request: HttpRequest) -> JsonResponse:
        files = request.FILES.getlist("files") or ([request.FILES["file"]] if "file" in request.FILES else [])
        if not files:
            return JsonResponse({"ok": False, "error": "No file uploaded"}, status=400)
        folder = request.POST.get("folder") or MediaAsset.FolderChoices.NEWS
        uploaded: list[dict] = []
        for f in files[:10]:
            title = Path(f.name).stem[:160] or "article-image"
            asset = MediaAsset(title=title, folder=folder, alt_text=title)
            save_media_asset(asset, f, user=request.user, to_webp=True)
            uploaded.append(
                {
                    "id": asset.pk,
                    "url": asset.file.url if asset.file else "",
                    "title": asset.title,
                    "width": asset.width,
                    "height": asset.height,
                }
            )
        return JsonResponse({"ok": True, "items": uploaded})
