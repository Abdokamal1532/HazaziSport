"""Unified position and event-type mappings + ISO country normalization."""

POSITION_MAP: dict[str, str] = {
    "G": "GK", "GK": "GK", "GOALKEEPER": "GK",
    "D": "DF", "DF": "DF", "DEFENDER": "DF", "CB": "DF", "RB": "DF", "LB": "DF", "WB": "DF",
    "M": "MF", "MF": "MF", "MIDFIELDER": "MF", "CM": "MF", "CDM": "MF", "CAM": "MF", "LM": "MF", "RM": "MF",
    "F": "FW", "FW": "FW", "FORWARD": "FW", "ATTACKER": "FW", "ST": "FW", "CF": "FW", "LW": "FW", "RW": "FW",
}

EVENT_TYPE_MAP: dict[str, str] = {
    "GOAL": "goal", "NORMAL GOAL": "goal",
    "OWN GOAL": "own_goal", "OWNGOAL": "own_goal",
    "PENALTY": "penalty", "PENALTY_GOAL": "penalty",
    "YELLOW CARD": "yellow", "YELLOWCARD": "yellow", "YELLOW": "yellow",
    "RED CARD": "red", "REDCARD": "red", "RED": "red",
    "SUBST": "subst", "SUBSTITUTION": "subst",
    "VAR": "var",
}

COUNTRY_ISO_MAP: dict[str, str] = {
    "SAUDI ARABIA": "SA", "SA": "SA", "KSA": "SA",
    "EGYPT": "EG", "EG": "EG",
    "ENGLAND": "GB", "UNITED KINGDOM": "GB", "GB": "GB", "ENG": "GB",
    "SPAIN": "ES", "ES": "ES",
    "ITALY": "IT", "IT": "IT",
    "GERMANY": "DE", "DE": "DE",
    "FRANCE": "FR", "FR": "FR",
    "PORTUGAL": "PT", "PT": "PT",
    "BRAZIL": "BR", "BR": "BR",
    "ARGENTINA": "AR", "AR": "AR",
    "MOROCCO": "MA", "MA": "MA",
    "ALGERIA": "DZ", "DZ": "DZ",
}


def map_position(raw: str) -> str:
    return POSITION_MAP.get((raw or "").strip().upper(), "MF")


def map_event_type(raw: str) -> str:
    key = (raw or "").strip().upper()
    if key in EVENT_TYPE_MAP:
        return EVENT_TYPE_MAP[key]
    if "SUBST" in key:
        return "subst"
    if "YELLOW" in key:
        return "yellow"
    if "RED" in key:
        return "red"
    if "VAR" in key:
        return "var"
    return "goal"


def map_country_iso(raw: str) -> str:
    key = (raw or "").strip().upper()
    return COUNTRY_ISO_MAP.get(key, key[:2] if len(key) >= 2 else "")
