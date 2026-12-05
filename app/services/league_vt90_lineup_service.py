"""Resolve VT90 substitutions only for an explicitly calculated S.V., never a missing rating."""
from copy import deepcopy
from app.services.league_substitution_service import resolve_lineup, lineup_options

SHORT_APPEARANCE_SV = "meno_di_15_minuti_senza_eventi_decisivi"


DATA_MISSING_REASONS = {"ruolo_non_disponibile","minutaggio_non_disponibile","statistiche_non_disponibili"}
CONFIRMED_SV_REASONS = {SHORT_APPEARANCE_SV,"non_ha_giocato","non_sceso_in_campo","assenza_confermata","sv_confermato"}


def vt90_sv_reason(rating):
    if not rating or rating.get("vt90") is not None or rating.get("provisional"):
        return None
    reason = rating.get("sv_reason") or rating.get("vt90_reason")
    # Explicit non-participation remains an absence even if a zero-minute model row lacks a role.
    if rating.get("played") is False and rating.get("minutes") in (None,0):
        return "non_ha_giocato"
    if reason in CONFIRMED_SV_REASONS:
        return reason
    if reason not in DATA_MISSING_REASONS and (rating.get("vt90_status") or rating.get("status"))=="sv":
        return reason or "sv_confermato"
    return None


def confirmed_vt90_sv(rating):
    return vt90_sv_reason(rating) is not None


def vt90_team(team, ratings, assignments):
    result = deepcopy(team)
    for player in result["players"]:
        rating = ratings.get(assignments.get(player["key"]),{})
        if player.get("appearance")!="unknown" and confirmed_vt90_sv(rating):
            player["appearance"] = "sv"
            player["vt90_sv_reason"] = vt90_sv_reason(rating)
    return result


def resolve_vt90_lineup(team, ratings, assignments, rules):
    return resolve_lineup(vt90_team(team,ratings,assignments),**lineup_options(rules))
