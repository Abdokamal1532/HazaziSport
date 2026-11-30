"""Write services for teams including duplicate team merging."""

from typing import Any

from django.db import transaction

from apps.teams.models import Team

EXTERNAL_ID_FIELDS = (
    "api_football_id",
    "thesportsdb_id",
    "football_data_id",
    "espn_id",
    "sportmonks_id",
)


@transaction.atomic
def update_team_manual(team: Team, data: dict[str, Any], user: Any = None) -> Team:
    """Apply manual admin edits and lock edited fields against automatic sync overwrites."""
    locked = set(team.manual_locked_fields or [])
    for field, value in data.items():
        if hasattr(team, field) and getattr(team, field) != value:
            setattr(team, field, value)
            locked.add(field)
    team.is_manual = True
    team.manual_locked_fields = sorted(locked)
    if user and user.is_authenticated:
        team.updated_by = user
    team.save()
    return team


@transaction.atomic
def toggle_featured_team(team: Team, user: Any = None) -> Team:
    team.is_featured = not team.is_featured
    if user and user.is_authenticated:
        team.updated_by = user
    team.save(update_fields=["is_featured", "updated_by", "updated_at"])
    return team


@transaction.atomic
def merge_teams(source: Team, target: Team, user: Any = None) -> Team:
    """Merge duplicate source team into target team, preserving external IDs and relations."""
    if source.pk == target.pk:
        raise ValueError("Cannot merge a team into itself.")

    # Preserve missing external provider IDs on target
    for ext_field in EXTERNAL_ID_FIELDS:
        src_val = getattr(source, ext_field)
        if src_val and not getattr(target, ext_field):
            setattr(source, ext_field, None)
            source.save(update_fields=[ext_field])
            setattr(target, ext_field, src_val)

    # Reassign players, standings, and matches dynamically if installed
    for rel_name in ("players", "standings", "home_matches", "away_matches", "lineups"):
        manager = getattr(source, rel_name, None)
        if manager is not None:
            fk_field = "home_team" if rel_name == "home_matches" else (
                "away_team" if rel_name == "away_matches" else "team"
            )
            manager.update(**{fk_field: target})

    if user and user.is_authenticated:
        target.updated_by = user
    target.save()
    source.delete()
    return target
