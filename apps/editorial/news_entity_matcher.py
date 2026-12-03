"""Smart multi-entity matcher linking scraped leagues, teams & players to Neon DB."""

from __future__ import annotations

from django.db.models import Q

from apps.leagues.models import League
from apps.players.models import Player
from apps.teams.models import Team

_ENTITY_ALIASES: dict[str, str] = {
    "إنتر ميلان": "Inter", "انتر ميلان": "Inter", "inter milan": "Inter",
    "إيه سي ميلان": "Milan", "ايه سي ميلان": "Milan", "ميلان": "Milan", "ac milan": "Milan",
    "بايرن ميونخ": "FC Bayern München", "بايرن ميونيخ": "FC Bayern München", "bayern munich": "FC Bayern München",
    "أتلتيكو مدريد": "Atlético Madrid", "اتلتيكو مدريد": "Atlético Madrid", "atletico madrid": "Atlético Madrid",
    "باريس سان جيرمان": "Paris Saint-Germain", "psg": "Paris Saint-Germain",
    "توتنهام": "Tottenham Hotspur", "توتنهام هوتسبير": "Tottenham Hotspur",
    "الدوري الإنجليزي": "Premier League", "الدوري الانجليزي": "Premier League", "english premier league": "Premier League",
    "الدوري الإسباني": "LaLiga", "الدوري الاسباني": "LaLiga", "spanish league": "LaLiga",
    "الدوري الإيطالي": "Serie A", "الدوري الايطالي": "Serie A", "italian league": "Serie A",
    "الدوري الألماني": "Bundesliga", "الدوري الالماني": "Bundesliga",
    "الدوري الفرنسي": "Ligue 1", "دوري أبطال أوروبا": "UEFA Champions League", "دوري ابطال اوروبا": "UEFA Champions League",
    "دوري روشن السعودي": "Saudi Pro League", "الدوري السعودي": "Saudi Pro League",
}


def match_one(model, ar_n: str, en_n: str):
    """Smart entity matcher: aliases -> exact -> first-word exact -> icontains."""
    alias = _ENTITY_ALIASES.get(ar_n.lower()) or _ENTITY_ALIASES.get(en_n.lower())
    candidates_en = [c for c in (alias, en_n) if c]

    q_exact = Q()
    if ar_n:
        q_exact |= Q(name_ar__iexact=ar_n)
    for c in candidates_en:
        q_exact |= Q(name__iexact=c)
    if q_exact:
        hit = model.objects.filter(q_exact).order_by("pk").first()
        if hit:
            return hit

    q_head = Q()
    if ar_n and " " in ar_n:
        head_ar = ar_n.split()[0]
        if len(head_ar) >= 4:
            q_head |= Q(name_ar__iexact=head_ar)
    if en_n and " " in en_n:
        head_en = en_n.split()[0]
        if len(head_en) >= 4:
            q_head |= Q(name__iexact=head_en)
    if q_head:
        hit = model.objects.filter(q_head).order_by("pk").first()
        if hit:
            return hit

    q_like = Q()
    if ar_n:
        q_like |= Q(name_ar__icontains=ar_n)
    for c in candidates_en:
        q_like |= Q(name__icontains=c)
    return model.objects.filter(q_like).order_by("pk").first() if q_like else None


def match_sports_entities(
    related: dict[str, list[dict[str, str]]],
) -> tuple[list[League], list[Team], list[Player]]:
    """Auto-link ALL scraped leagues, teams & players to our Neon DB records."""
    leagues: dict[int, League] = {}
    teams: dict[int, Team] = {}
    players: dict[int, Player] = {}

    for item in related.get("leagues") or []:
        hit = match_one(League, item.get("name", "").strip(), item.get("en", "").strip())
        if hit:
            leagues[hit.pk] = hit

    for item in related.get("teams") or []:
        hit = match_one(Team, item.get("name", "").strip(), item.get("en", "").strip())
        if hit:
            teams[hit.pk] = hit

    for item in related.get("players") or []:
        raw_ar = (
            item.get("name", "")
            .split(" قلب ")[0]
            .split(" مهاجم")[0]
            .split(" وسط")[0]
            .split(" حارس")[0]
            .split(" مدافع")[0]
            .strip()
        )
        hit = match_one(Player, raw_ar, item.get("en", "").strip())
        if hit:
            players[hit.pk] = hit

    return list(leagues.values()), list(teams.values()), list(players.values())
