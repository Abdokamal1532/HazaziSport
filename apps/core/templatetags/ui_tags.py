"""Template tags for SVG icons, URL query preservation, and pitch grid CSS vars."""

from datetime import timedelta, timezone
from typing import Any

from django import template
from django.utils.safestring import mark_safe

register = template.Library()
JORDAN_TZ = timezone(timedelta(hours=3))

ICON_PATHS: dict[str, str] = {
    "layout-dashboard": '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
    "trophy": '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/>',
    "award": '<circle cx="12" cy="8" r="6"/><path d="M15.477 12.89 17 22l-5-3-5 3 1.523-9.11"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/>',
    "cpu": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><line x1="2" x2="22" y1="12" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    "log-out": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
    "panel-right-close": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M15 3v18"/><path d="m8 9 3 3-3 3"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "edit-3": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "trash-2": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/>',
    "eye": '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
    "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "refresh-cw": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "star": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
}


@register.simple_tag
def ui_icon(name: str, size: int = 18) -> str:
    """Render an inline Lucide-style SVG icon with consistent 1.75 stroke width."""
    inner = ICON_PATHS.get(name, ICON_PATHS["trophy"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{inner}</svg>'
    )
    return mark_safe(svg)


@register.simple_tag(takes_context=True)
def query_transform(context: dict[str, Any], **kwargs: Any) -> str:
    """Preserve existing GET query parameters while updating pagination/filter keys."""
    request = context["request"]
    updated = request.GET.copy()
    for key, value in kwargs.items():
        if value is None or value == "":
            updated.pop(key, None)
        else:
            updated[key] = str(value)
    return updated.urlencode()


@register.simple_tag
def pitch_grid_vars(grid_row: int | None, grid_col: int | None, max_rows: int = 5) -> str:
    """Convert API-Football grid_row:grid_col into CSS custom properties --row and --col."""
    row = max(1, int(grid_row or 1))
    col = max(1, int(grid_col or 1))
    top_pct = min(90, max(12, int(92 - ((row - 1) / max(1, max_rows - 1)) * 74)))
    left_pct = min(88, max(12, int((col / 5) * 100)))
    return mark_safe(f"--row:{top_pct}%;--col:{left_pct}%;")


@register.filter
def tsdb_img(url: str, size: str = "small") -> str:
    """Append /small (250px) or /tiny (50px) to TheSportsDB image URLs for ultra-fast loading."""
    if not url:
        return ""
    text = str(url).strip()
    if (
        "thesportsdb.com" in text
        and size in ("tiny", "small", "medium")
        and not text.endswith(("/tiny", "/small", "/medium"))
    ):
        return f"{text.rstrip('/')}/{size}"
    return text


@register.filter
def jordan_time(value: Any, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """Convert an aware datetime to Jordan time (UTC+3 / Asia/Amman)."""
    if not value or not hasattr(value, "astimezone"):
        return "—"
    return value.astimezone(JORDAN_TZ).strftime(fmt)
