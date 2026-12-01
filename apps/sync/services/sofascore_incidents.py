"""Apply ALL SofaScore match incidents (goals, penalties, cards, subs, VAR, periods & injury time)."""

from typing import Any

from apps.matches.models import LineupChange, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.sync.mappings.positions import map_position
from apps.teams.models import Team


def get_or_create_sofa_player(team: Team, p_info: dict[str, Any], shirt: int | None = None) -> Player | None:
    clean = (p_info.get("name") or p_info.get("shortName") or "").strip()[:160]
    if not clean:
        return None
    ext_id = str(p_info.get("id") or "")
    ar = ((p_info.get("fieldTranslations") or {}).get("nameTranslation") or {}).get("ar") or ""
    if ext_id and (found := Player.objects.filter(sofascore_id=ext_id).first()):
        return found
    if existing := Player.objects.filter(team=team, name__iexact=clean).first():
        if ext_id and not existing.sofascore_id and not Player.objects.filter(sofascore_id=ext_id).exists():
            existing.sofascore_id = ext_id
            existing.save(update_fields=["sofascore_id", "updated_at"])
        return existing
    use_ext = ext_id if ext_id and not Player.objects.filter(sofascore_id=ext_id).exists() else None
    return Player.objects.create(
        name=clean, name_ar=ar[:160], team=team,
        position=map_position(str(p_info.get("position") or "")),
        shirt_number=shirt, sofascore_id=use_ext, source="sofascore",
    )


def apply_sofascore_incidents(match: Match, raw: dict[str, Any]) -> int:
    """Apply ALL SofaScore incidents: goals, penalties, cards, VAR, subs, periods & injury time."""
    saved = 0
    for inc in raw.get("incidents") or []:
        itype, minute = (inc.get("incidentType") or "").lower(), int(inc.get("time") or 0)
        extra = int(inc.get("addedTime") or 0) or None
        if minute <= 0 and itype not in ("period", "injurytime"):
            continue
        team = match.home_team if inc.get("isHome") else match.away_team
        if itype in ("goal", "ingamepenalty"):
            cls = inc.get("incidentClass") or ""
            ev_type = (
                MatchEvent.EventType.OTHER if cls == "missed"
                else MatchEvent.EventType.OWN_GOAL if cls == "ownGoal"
                else MatchEvent.EventType.PENALTY if (cls == "penalty" or itype == "ingamepenalty")
                else MatchEvent.EventType.GOAL
            )
            detail = "ركلة جزاء ضائعة" if cls == "missed" else str(cls or "هدف")[:160]
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=max(1, minute), type=ev_type,
                player=get_or_create_sofa_player(team, inc.get("player") or {}),
                defaults={"extra_minute": extra, "related_player": get_or_create_sofa_player(team, inc.get("assist1") or {}), "detail": detail},
            )
            saved += 1
        elif itype == "card":
            cls = (inc.get("incidentClass") or "").lower()
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute,
                type=MatchEvent.EventType.RED if "red" in cls else MatchEvent.EventType.YELLOW,
                player=get_or_create_sofa_player(team, inc.get("player") or {}),
                defaults={"extra_minute": extra, "detail": str(inc.get("reason") or cls)[:160]},
            )
            saved += 1
        elif itype == "substitution":
            out_info, in_info = inc.get("playerOut") or {}, inc.get("playerIn") or {}
            out_p, in_p = get_or_create_sofa_player(team, out_info), get_or_create_sofa_player(team, in_info)
            out_n, in_n = out_info.get("name") or "", in_info.get("name") or ""
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=MatchEvent.EventType.SUBST, player=out_p,
                defaults={"extra_minute": extra, "related_player": in_p, "detail": f"تبديل: خروج {out_n} · دخول {in_n}"[:160]},
            )
            if out_p:
                LineupPlayer.objects.filter(lineup__match=match, lineup__team=team, player=out_p).update(subbed_out_minute=minute)
            if in_p:
                LineupPlayer.objects.filter(lineup__match=match, lineup__team=team, player=in_p).update(subbed_in_minute=minute)
            LineupChange.objects.get_or_create(
                match=match, team=team, field=LineupChange.FieldChoices.PLAYER, minute=minute,
                defaults={"old_value": out_n[:160], "new_value": in_n[:160]},
            )
            saved += 1
        elif itype == "vardecision":
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=MatchEvent.EventType.VAR,
                player=get_or_create_sofa_player(team, inc.get("player") or {}),
                defaults={"extra_minute": extra, "detail": str(inc.get("incidentClass") or "VAR")[:160]},
            )
            saved += 1
        elif itype == "injurytime":
            length = inc.get("length") or extra or 0
            MatchEvent.objects.get_or_create(
                match=match, team=match.home_team, minute=max(1, minute), type=MatchEvent.EventType.DELAY, player=None,
                defaults={"detail": f"وقت بدل ضائع: +{length} دقائق"[:160]},
            )
            saved += 1
        elif itype == "period":
            txt = str(inc.get("text") or "").upper()
            p_type = MatchEvent.EventType.HALFTIME if txt == "HT" else (MatchEvent.EventType.FULLTIME if txt in ("FT", "AET", "AP") else MatchEvent.EventType.KICKOFF)
            MatchEvent.objects.get_or_create(
                match=match, team=match.home_team, minute=max(0, minute), type=p_type, player=None,
                defaults={"detail": f"{txt} ({inc.get('homeScore', '')}-{inc.get('awayScore', '')})"[:160]},
            )
            saved += 1
    return saved
