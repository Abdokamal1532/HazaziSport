"""Apply LiveScore public incidents (goals, assists, cards, penalties, subs, VAR) into MatchEvent."""

from typing import Any

from apps.matches.models import Match, MatchEvent
from apps.players.models import Player
from apps.teams.models import Team

_LS_EVENT_MAP: dict[int, tuple[str, str]] = {
    36: (MatchEvent.EventType.GOAL, "هدف"),
    37: (MatchEvent.EventType.PENALTY, "ركلة جزاء"),
    39: (MatchEvent.EventType.OWN_GOAL, "هدف عكسي"),
    38: (MatchEvent.EventType.OTHER, "ركلة جزاء ضائعة"),
    40: (MatchEvent.EventType.OTHER, "ركلة جزاء ضائعة"),
    41: (MatchEvent.EventType.OTHER, "ركلة جزاء ضائعة"),
    43: (MatchEvent.EventType.YELLOW, "بطاقة صفراء"),
    44: (MatchEvent.EventType.RED, "بطاقة حمراء (إنذار ثانٍ)"),
    45: (MatchEvent.EventType.RED, "بطاقة حمراء مباشرة"),
    62: (MatchEvent.EventType.VAR, "قرار VAR"),
}


def _find_or_create_ls_player(team: Team, name: str) -> Player | None:
    clean = (name or "").strip()[:160]
    if not clean:
        return None
    existing = Player.objects.filter(team=team, name__iexact=clean).first()
    if existing:
        return existing
    return Player.objects.create(name=clean, team=team, source=Player.SourceChoices.SOFASCORE)


def _iter_ls_items(raw: dict[str, Any]) -> list[dict[str, Any]]:
    incs = raw.get("Incs") or {}
    if not isinstance(incs, dict):
        return []
    out: list[dict[str, Any]] = []
    for period_items in incs.values():
        if isinstance(period_items, list):
            out.extend(period_items)
    return out


def apply_livescore_incidents(match: Match, raw: dict[str, Any]) -> int:
    """Save ALL goals, assists, penalties, cards, subs & VAR from LiveScore /incidents/soccer/{eid}."""
    saved = 0
    for item in _iter_ls_items(raw):
        minute = int(item.get("Min") or 0)
        extra = int(item.get("MinEx") or 0) or None
        if minute <= 0:
            continue
        team = match.home_team if int(item.get("Nm") or 1) == 1 else match.away_team
        sub_incs = item.get("Incs") or []

        # Nested goal + assist or substitution pair
        if sub_incs and isinstance(sub_incs, list):
            types = {int(s.get("IT") or 0): s for s in sub_incs if isinstance(s, dict)}
            goal_it = next((t for t in (36, 37, 39) if t in types), None)
            if goal_it is not None:
                ev_type, label = _LS_EVENT_MAP[goal_it]
                scorer = _find_or_create_ls_player(team, str(types[goal_it].get("Pn") or ""))
                assist_obj = types.get(63)
                assister = _find_or_create_ls_player(team, str(assist_obj.get("Pn") or "")) if assist_obj else None
                _, created = MatchEvent.objects.get_or_create(
                    match=match, team=team, minute=minute, type=ev_type, player=scorer,
                    defaults={"extra_minute": extra, "related_player": assister, "detail": label},
                )
                saved += int(created)
                continue
            if 60 in types or 61 in types or 10 in types:
                out_p = _find_or_create_ls_player(team, str((types.get(61) or {}).get("Pn") or ""))
                in_p = _find_or_create_ls_player(team, str((types.get(60) or types.get(10) or {}).get("Pn") or ""))
                out_n = out_p.name if out_p else ""
                in_n = in_p.name if in_p else ""
                _, created = MatchEvent.objects.get_or_create(
                    match=match, team=team, minute=minute, type=MatchEvent.EventType.SUBST, player=out_p,
                    defaults={"extra_minute": extra, "related_player": in_p, "detail": f"تبديل: خروج {out_n} · دخول {in_n}"[:160]},
                )
                saved += int(created)
                continue

        it = int(item.get("IT") or 0)
        if it in _LS_EVENT_MAP:
            ev_type, label = _LS_EVENT_MAP[it]
            player = _find_or_create_ls_player(team, str(item.get("Pn") or ""))
            _, created = MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=ev_type, player=player,
                defaults={"extra_minute": extra, "detail": label},
            )
            saved += int(created)
    return saved
