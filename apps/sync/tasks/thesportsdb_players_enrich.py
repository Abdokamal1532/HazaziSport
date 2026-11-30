"""Overnight resumable enrichment of ALL incomplete players from TheSportsDB with strict Soccer+Club/DOB verification."""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.db.models import Q

from apps.players.models import Player
from apps.sync.dto import PlayerDTO
from apps.sync.mappers import thesportsdb as tsdb_mapper
from apps.sync.mappings.positions import map_country_iso
from apps.sync.matching.resolver import _enrich_player_fields
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.thesportsdb import TheSportsDBProvider
from apps.sync.quota import QuotaExceededError
from apps.teams.services.squad_enrich import clean_club_name


def is_verified_player_match(player: Player, dto: PlayerDTO) -> bool:
    """Strict verification to prevent hockey/wrong-player mismatches: Soccer + Name + (Club OR DOB OR Nat)."""
    sport = str(dto.raw_api_data.get("strSport") or "").strip().lower()
    if sport != "soccer":
        return False

    name_sc = name_similarity(player.name, dto.name)
    if name_sc < 75.0:
        return False

    # Secondary check 1: Club match
    club_ok = False
    if player.team and dto.raw_api_data.get("strTeam"):
        c_local = clean_club_name(player.team.name)
        c_remote = clean_club_name(str(dto.raw_api_data["strTeam"]))
        club_ok = name_similarity(c_local, c_remote) >= 65.0

    # Secondary check 2: Exact Birth Date match
    dob_ok = bool(player.birth_date and dto.birth_date and player.birth_date == dto.birth_date)

    # Secondary check 3: Very strong full-name match (>=90%) + matching nationality
    cand_nat = map_country_iso(str(dto.raw_api_data.get("strNationality") or ""))
    nat_ok = bool(
        name_sc >= 90.0
        and player.nationality
        and cand_nat
        and cand_nat.upper() == player.nationality.upper()
    )

    return club_ok or dob_ok or nat_ok


def _eta_text(remaining: int) -> str:
    total_mins = max(1, round((remaining * 2.5) / 60))
    hours, mins = divmod(total_mins, 60)
    return f"المتبقي ~{hours}س {mins}د" if hours else f"المتبقي ~{mins} دقيقة"


def run_enrich_all_incomplete_players(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Resumable overnight batch: enriches every player missing photo/bio/height with strict verification."""
    qs = (
        Player.objects.select_related("team")
        .filter(Q(cutout_url="", thumb="") | Q(bio="") | Q(height=""))
        .order_by("id")
    )
    force_recheck = bool((params or {}).get("force_recheck"))
    targets = [p for p in qs if force_recheck or not (p.raw_api_data or {}).get("_tsdb_checked")]

    if not targets:
        return {
            "created": 0,
            "updated": 0,
            "pending": 0,
            "description": "تم فحص وإثراء جميع اللاعبين الناقصين مسبقاً ✔",
            "samples": [],
        }

    provider = TheSportsDBProvider()
    provider.max_retries = 4
    provider.rate_limit_wait_seconds = 61

    total = len(targets)
    updated, skipped_unverified = 0, 0
    samples: list[dict[str, str]] = []

    if on_progress:
        on_progress(
            1,
            f"بدء إثراء {total} لاعب ناقص من TheSportsDB · {_eta_text(total)}",
            f"▶ تم رصد {total} لاعب يحتاجون صور أو بيانات إضافية (مع تحقق صارم: كرة قدم + النادي/الميلاد)",
            0,
            0,
        )

    for idx, player in enumerate(targets, start=1):
        pct = max(1, min(98, int((idx / total) * 98)))
        team_label = player.team.name if player.team else "—"
        if on_progress and (idx == 1 or idx % 3 == 0 or idx == total):
            on_progress(
                pct,
                f"فحص اللاعب ({idx}/{total}): {player.name} ({team_label}) · {_eta_text(total - idx)}",
                f"[{idx}/{total}] بحث عن {player.name} ({team_label})...",
                0,
                updated,
            )

        try:
            raw = provider.search_player(player.name)
            dtos = tsdb_mapper.map_players(raw)
        except (ProviderError, QuotaExceededError) as exc:
            if on_progress:
                on_progress(pct, f"تنبيه عند {player.name} — متابعة...", f"⚠ تخطي {player.name}: {exc}", 0, updated)
            continue

        verified = next((d for d in dtos if is_verified_player_match(player, d)), None)

        if verified:
            try:
                full_raw = provider.lookup_player(verified.external_id)
                full_dtos = tsdb_mapper.map_players({"player": full_raw.get("players") or []})
                if full_dtos and is_verified_player_match(player, full_dtos[0]):
                    verified = full_dtos[0]
            except (ProviderError, QuotaExceededError):
                pass

            with transaction.atomic():
                if (
                    verified.external_id
                    and not player.thesportsdb_id
                    and not Player.objects.filter(thesportsdb_id=verified.external_id).exclude(pk=player.pk).exists()
                ):
                    player.thesportsdb_id = verified.external_id
                    player.save(update_fields=["thesportsdb_id", "updated_at"])
                verified.raw_api_data["_tsdb_checked"] = True
                _enrich_player_fields(player, verified)
            updated += 1
            if len(samples) < 25:
                samples.append({
                    "type": "لاعب محدّث (TheSportsDB)",
                    "title": player.name,
                    "meta": f"{team_label} · صورة: {'✔' if (player.cutout_url or player.thumb) else '—'} · نبذة: {'✔' if player.bio else '—'}",
                })
            if on_progress:
                on_progress(
                    pct,
                    f"✔ تم تحديث {player.name} ({idx}/{total}) · {_eta_text(total - idx)}",
                    f"✔ طابق وتم حفظ {player.name} ({team_label})",
                    0,
                    updated,
                )
        else:
            skipped_unverified += 1
            player.raw_api_data = {**(player.raw_api_data or {}), "_tsdb_checked": True}
            player.save(update_fields=["raw_api_data", "updated_at"])

    return {
        "created": 0,
        "updated": updated,
        "pending": 0,
        "description": (
            f"اكتمل إثراء اللاعبين من TheSportsDB: تم تحديث {updated} لاعب متطابق بدقة من أصل {total} لاعب "
            f"(وتم تخطي {skipped_unverified} لعدم توفر تطابق مؤكد للنادي/تاريخ الميلاد)."
        ),
        "samples": samples,
    }
