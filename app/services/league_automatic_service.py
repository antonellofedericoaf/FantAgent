"""Automatic, explicit-about-assumptions preparation; only exceptions need review."""
from copy import deepcopy
from fastapi import HTTPException
from app.services.league_file_parser import normalize
from app.services.league_substitution_service import lineup_options
from app.services.league_player_matcher import suggest
from app.services.league_vt90_lineup_service import resolve_vt90_lineup, confirmed_vt90_sv
from app.services.league_simulation_engine import select_original_eleven, rounded, has_original_vote


def match_player(player, candidates, learned):
    source = (normalize(player["name"]), player["role"], str(player.get("club_code") or "").upper())
    saved = learned.get(source)
    if saved is not None:
        candidate = next((c for c in candidates if saved==c["player_id"] or saved in c.get("source_ids",[])),None)
        if candidate:
            return candidate["player_id"], [], True
    pid, suggestions = suggest(player,candidates)
    return pid, suggestions, False


def automatic_fixture(fixture, ratings, assignments, corrections, confirmed_keys, rules):
    result = deepcopy(fixture)
    doubts, inferred = [], []
    vote_field = "vt90"
    has_ratings = any(r.get(vote_field) is not None for r in ratings.values())
    for side in ["home","away"]:
        team = result[side]
        # Unknown rows must not be interpreted as S.V. and silently replaced.
        for player in team["players"]:
            patch = corrections.get(player["key"])
            if patch:
                values = patch.model_dump(exclude_unset=True)
                player.update({k:v for k,v in values.items() if k != "source_confirmed"})
                if values.get("appearance")=="sv":
                    player.update(vote=None,fantasy_vote=None,confirmed_bonus=None)
                if values.get("confirmed_bonus") is not None and player.get("fantasy_vote") is not None:
                    base = rounded(player["fantasy_vote"]-values["confirmed_bonus"])
                    if not 0 <= base <= 10:
                        raise HTTPException(422,player["name"]+": fantavoto e bonus devono dare un voto base tra 0 e 10.")
                    player["vote"] = base
                elif "vote" in values and player.get("vote") is not None and player.get("fantasy_vote") is not None:
                    player["confirmed_bonus"] = rounded(player["fantasy_vote"]-player["vote"])
            player["association_confirmed"] = player["key"] in confirmed_keys
            rating = ratings.get(assignments.get(player["key"]),{})
            bonus = player.get("confirmed_bonus")
            if player.get("vote") is None and player.get("fantasy_vote") is not None:
                if bonus is None and rules.get("game_mode")!="mantra" and rating.get("vt90") is not None and rating.get("fvt90") is not None \
                        and not rating.get("provisional") and not rating.get("fantasy_missing"):
                    bonus = rounded(rating["fvt90"]-rating["vt90"])
                    player["bonus_origin"] = "standard_vt90"
                if bonus is not None and 0 <= player["fantasy_vote"]-bonus <= 10:
                    player["vote"] = rounded(player["fantasy_vote"]-bonus)
                    player["confirmed_bonus"] = bonus
                    if player.get("bonus_origin")=="standard_vt90":
                        inferred.append(player["key"])
        selected, _, _ = select_original_eleven(team,**lineup_options(rules))
        vt90_selected = resolve_vt90_lineup(team,ratings,assignments,rules)["players"]
        vt90_relevant = {p["key"] for p in vt90_selected}
        relevant = {p["key"] for p in selected} | vt90_relevant
        # Only unknown reserves that could change the actual XI require confirmation.
        unknown = [p for p in team["players"] if p["bench"] and p.get("appearance")=="unknown"]
        def possible_keys(keys):
            hypothetical = {**team,"players":[{**p,"appearance":"played"} if p["key"] in keys else p for p in team["players"]]}
            return ({p["key"] for p in select_original_eleven(hypothetical,**lineup_options(rules))[0]}
                    | {p["key"] for p in resolve_vt90_lineup(hypothetical,ratings,assignments,rules)["players"]})
        possible = possible_keys({p["key"] for p in unknown}) if unknown else set()
        for player in unknown:
            if player["key"] in possible_keys({player["key"]}):
                possible.add(player["key"])
        for player in team["players"]:
            key = player["key"]
            needed = key in relevant or (player["bench"] and player.get("appearance")=="unknown" and key in possible)
            if not needed:
                continue
            reasons = []
            pid = assignments.get(key)
            rating = ratings.get(pid,{})
            if pid is None:
                reasons.append("Nome da associare")
            elif rules.get("game_mode")!="mantra" and rating.get("classic_role") and rating["classic_role"].upper()!=player["role"] and not player["association_confirmed"]:
                reasons.append("Ruolo diverso: conferma l’identità mantenendo il ruolo della tua lega")
            if rules.get("game_mode")=="mantra" and not player.get("mantra_roles"):
                reasons.append("Ruoli Mantra da indicare nei dettagli")
            if player.get("appearance")=="unknown":
                reasons.append("Presenza del voto da verificare")
            if player.get("appearance")!="sv":
                if player.get("fantasy_vote") is None:
                    reasons.append("Fantavoto non leggibile")
                elif player.get("vote") is None and has_ratings and rating.get("vt90") is not None:
                    reasons.append("Bonus della lega da indicare: non ricavabile con certezza")
            missing_vt90 = bool(pid is not None and key in vt90_relevant and has_original_vote(player)
                                and has_ratings and not confirmed_vt90_sv(rating)
                                and (rating.get(vote_field) is None or rating.get("provisional")))
            if missing_vt90:
                if rating.get("provisional"):
                    reasons.append("VT90 provvisorio: la partita risulta ancora non conclusa")
                elif rating.get("sv_reason"):
                    reasons.append("VT90 S.V.: "+str(rating["sv_reason"]))
                elif rating:
                    reasons.append("VT90 non calcolato: dati insufficienti o identità da verificare")
                else:
                    reasons.append("VT90 assente per l’identità associata: verifica l’abbinamento o i dati della giornata")
            if reasons:
                doubts.append({"key":key,"side":side,"name":player["name"],"role":player["role"],
                    "bench":player["bench"],"appearance":player.get("appearance","played" if player.get("vote") is not None else "sv"),
                    "vote":player.get("vote"),"fantasy_vote":player.get("fantasy_vote"),
                    "confirmed_bonus":player.get("confirmed_bonus"),"selected_id":pid,
                    "reasons":reasons,"missing_vt90":missing_vt90})
    active = {p["key"] for side in ["home","away"] for p in
              [*select_original_eleven(result[side],**lineup_options(rules))[0],
               *resolve_vt90_lineup(result[side],ratings,assignments,rules)["players"]]}
    return result, doubts, [key for key in inferred if key in active]
