"""Deterministic match status mappings per provider (no guessing on unknown codes)."""


class UnknownStatusError(ValueError):
    """Raised when a provider returns a status code not in our explicit mapping."""


STATUS_MAPS: dict[str, dict[str, str]] = {
    "api_football": {
        "TBD": "scheduled", "NS": "scheduled",
        "1H": "live", "2H": "live", "ET": "live", "P": "live", "LIVE": "live",
        "HT": "halftime", "BT": "halftime",
        "FT": "finished", "AET": "finished", "PEN": "finished",
        "PST": "postponed", "SUSP": "postponed", "INT": "postponed",
        "CANC": "cancelled", "ABD": "cancelled", "AWD": "finished", "WO": "finished",
    },
    "sportmonks": {
        "NS": "scheduled", "TBA": "scheduled",
        "LIVE": "live", "INPLAY_1ST_HALF": "live", "INPLAY_2ND_HALF": "live", "INPLAY_ET": "live", "INPLAY_PENALTIES": "live",
        "HT": "halftime", "BREAK": "halftime",
        "FT": "finished", "AET": "finished", "FT_PEN": "finished", "PEN": "finished",
        "POSTP": "postponed", "DELAYED": "postponed", "SUSP": "postponed",
        "CANCL": "cancelled", "ABAN": "cancelled", "DELETED": "cancelled",
    },
    "football_data": {
        "SCHEDULED": "scheduled", "TIMED": "scheduled",
        "IN_PLAY": "live", "LIVE": "live",
        "PAUSED": "halftime",
        "FINISHED": "finished", "AWARDED": "finished",
        "POSTPONED": "postponed", "SUSPENDED": "postponed",
        "CANCELLED": "cancelled",
    },
    "espn": {
        "STATUS_SCHEDULED": "scheduled", "PRE": "scheduled",
        "STATUS_IN_PROGRESS": "live", "STATUS_FIRST_HALF": "live", "STATUS_SECOND_HALF": "live",
        "STATUS_HALFTIME": "halftime",
        "STATUS_FULL_TIME": "finished", "STATUS_FINAL": "finished", "POST": "finished",
        "STATUS_POSTPONED": "postponed",
        "STATUS_CANCELED": "cancelled",
    },
    "thesportsdb": {
        "NS": "scheduled", "NOT STARTED": "scheduled", "TBD": "scheduled",
        "1H": "live", "2H": "live", "ET": "live", "LIVE": "live",
        "HT": "halftime",
        "FT": "finished", "MATCH FINISHED": "finished", "AET": "finished", "PEN": "finished", "AOT": "finished",
        "PST": "postponed", "POSTPONED": "postponed", "SUSP": "postponed",
        "CANC": "cancelled", "CANCELLED": "cancelled", "ABD": "cancelled",
    },
}


def map_status(provider: str, raw_code: str) -> str:
    code = (raw_code or "").strip().upper()
    mapping = STATUS_MAPS.get(provider, {})
    if code not in mapping:
        raise UnknownStatusError(f"Unknown status '{raw_code}' from provider '{provider}'")
    return mapping[code]
