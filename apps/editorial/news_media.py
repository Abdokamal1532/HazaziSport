"""Download external news images, compress to WebP & store directly in Neon DB (MediaAsset + StoredMediaFile)."""

from __future__ import annotations

import hashlib
import io
from contextlib import suppress

import httpx
from django.core.files.base import ContentFile
from PIL import Image

from apps.editorial.models import MediaAsset


def _to_webp_bytes(raw: bytes, *, max_width: int = 1200, quality: int = 82) -> tuple[bytes, int, int, str]:
    """Convert raw image bytes to optimized WebP (falls back to original bytes if unsupported)."""
    try:
        img = Image.open(io.BytesIO(raw))
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        w, h = img.size
        if w > max_width:
            new_h = max(1, int(h * (max_width / w)))
            img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)
            w, h = img.size
        buf = io.BytesIO()
        img.save(buf, format="WEBP", quality=quality, method=4)
        return buf.getvalue(), w, h, "webp"
    except Exception:
        return raw, 0, 0, "jpg"


def store_news_image_in_db(
    client: httpx.Client,
    img_url: str,
    *,
    title: str = "",
    tags: str = "",
) -> MediaAsset | None:
    """Download an external image, convert to WebP, and persist in Neon DB via MediaAsset/StoredMediaFile."""
    url = (img_url or "").strip()
    if not url or not url.startswith(("http://", "https://")):
        return None

    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:14]
    filename = f"ys_{digest}.webp"
    existing = MediaAsset.objects.filter(file__endswith=filename).first()
    if existing:
        return existing

    try:
        r = client.get(url, timeout=15.0, follow_redirects=True)
        if r.status_code != 200 or len(r.content) < 512:
            return None
        ctype = (r.headers.get("content-type") or "").lower()
        if "image" not in ctype and not url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return None
    except Exception:
        return None

    data, w, h, ext = _to_webp_bytes(r.content)
    final_name = f"ys_{digest}.{ext}"
    cf = ContentFile(data, name=final_name)
    cf.content_type = "image/webp" if ext == "webp" else "image/jpeg"

    with suppress(Exception):
        asset = MediaAsset(
            title=(title or f"صورة خبر {digest}")[:180],
            folder=MediaAsset.FolderChoices.NEWS,
            alt_text=(title or "")[:220],
            copyright_text="هزازي سبورت",
            tags=(tags or "أخبار")[:240],
            width=w,
            height=h,
            file_size_kb=max(1, len(data) // 1024),
        )
        asset.file.save(final_name, cf, save=True)
        return asset
    return None
