"""Write services for players including Pillow WebP conversion and duplicate merge."""

from io import BytesIO
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image

from apps.players.models import Player


def convert_to_webp(uploaded_file: Any, max_size: tuple[int, int] = (512, 512)) -> ContentFile:
    """Resize and convert an uploaded player portrait to WebP safely via Pillow."""
    img = Image.open(uploaded_file)
    img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
    img.thumbnail(max_size, Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="WEBP", quality=85)
    base_name = getattr(uploaded_file, "name", "player").rsplit(".", 1)[0]
    return ContentFile(buf.getvalue(), name=f"{base_name}.webp")


@transaction.atomic
def save_player_manual(player: Player, uploaded_photo: Any = None, user: Any = None) -> Player:
    if uploaded_photo:
        player.photo = convert_to_webp(uploaded_photo)
    player.is_manual = True
    if user and user.is_authenticated:
        if not player.pk and not player.created_by_id:
            player.created_by = user
        player.updated_by = user
    player.save()
    return player


@transaction.atomic
def merge_players(source: Player, target: Player, user: Any = None) -> Player:
    if source.pk == target.pk:
        raise ValueError("Cannot merge a player into themselves.")
    for f in ("api_football_id", "thesportsdb_id", "football_data_id", "espn_id", "sportmonks_id"):
        val = getattr(source, f)
        if val and not getattr(target, f):
            setattr(source, f, None)
            source.save(update_fields=[f])
            setattr(target, f, val)
    if user and user.is_authenticated:
        target.updated_by = user
    target.save()
    source.delete()
    return target
