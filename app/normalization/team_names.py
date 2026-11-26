import re
import unicodedata


CLUB_TOKENS = {
    "1",
    "1908",
    "acs",
    "ac",
    "as",
    "city",
    "fc",
    "kety",
    "emmi",
    "nk",
    "pot",
    "sc",
    "ss",
    "ssc",
    "stiinta",
    "szombathelyi",
}
COUNTRY_TOKENS = {
    "bel", "cro", "eng", "esp", "fra", "ger",
    "gre", "ita", "sco", "sui", "tur", "uae", "wal",
}
YOUTH_TOKENS = {"u19", "u20", "u21", "u23", "primavera", "b"}
ALIASES = {
    "ferencvarosi tc": "ferencvaros",
    "ferencvarosi": "ferencvaros",
    "ferencvaros tc": "ferencvaros",
    "a coruna": "deportivo coruna",
    "deportivo de a coruna": "deportivo coruna",
    "aris": "aris thessaloniki",
    "augusta": "augsburg",
    "barcellona": "barcelona",
    "brest": "stade brestois",
    "fsv mainz 05": "mainz",
    "magonza": "mainz",
    "manchester utd": "manchester united",
    "nizza": "nice",
    "union berlino": "union berlin",
    "basilea": "basel",
    "internazionale": "inter",
    "internazionale milano": "inter",
    "queens park rangers": "qpr",
    "st etienne": "saint etienne",
    "saint a tienne": "saint etienne",
    "st liege": "standard liege",
}


def canonical_team_name(value):
    normalized = unicodedata.normalize(
        "NFKD",
        (value or "").casefold(),
    )
    plain = "".join(
        char if char.isalnum() else " "
        for char in normalized
        if not unicodedata.combining(char)
    )
    words = [
        word
        for word in re.sub(r"\s+", " ", plain).split()
        if (
            word not in CLUB_TOKENS
            and word not in COUNTRY_TOKENS
        )
    ]
    name = " ".join(words)
    return ALIASES.get(name, name)


def same_team(first, second):
    left = canonical_team_name(first)
    right = canonical_team_name(second)
    if left == right:
        return True
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    left_youth = left_tokens & YOUTH_TOKENS
    right_youth = right_tokens & YOUTH_TOKENS
    if left_youth != right_youth:
        return False
    common = left_tokens & right_tokens
    if not any(len(token) >= 5 for token in common):
        return False
    return (
        left_tokens <= right_tokens
        or right_tokens <= left_tokens
    )
