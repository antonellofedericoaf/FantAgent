"""Deterministic comparison under selected Classico rules and original bonus points."""
from collections import Counter
from app.services.league_lineup_review import review_lineup
from app.services.league_modifier_service import modifiers
from decimal import Decimal, ROUND_HALF_UP
from app.services.league_substitution_service import has_original_vote, resolve_lineup, lineup_options

D = lambda value: Decimal(str(value))


def rounded(value):
    return float(D(value).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def goals(total, first=66, interval=4):
    return 0 if D(total) < D(first) else int((D(total)-D(first)) // D(interval)) + 1


def select_original_eleven(team, max_substitutions=3, **options):
    lineup = resolve_lineup(team,max_substitutions,**options)
    return lineup["players"],lineup["substitutions"],lineup["issues"]


def _calculate_fixture(fixture, ratings, assignments, rules, score_mode="both"):
    rules = {**rules,"vote_type":"pure"}
    result = {"home": {}, "away": {}, "issues": [], "rules": rules,
              "original_score": fixture.get("original_score"), "complete": False,
              "mode": "same_league_original_bonus", "model_version": rules.get("model_version")}
    vote_field = "vt90"
    all_deltas = []
    side_issues = {}
    for side in ["home", "away"]:
        team = fixture[side]
        lineup = resolve_lineup(team,**lineup_options(rules))
        players,substitutions,issues = lineup["players"],lineup["substitutions"],list(lineup["issues"])
        short_team = lineup["short_team"]
        total, simulated, rows, chosen = D(0), D(0), [], []
        advantage = D(rules["home_advantage"] if side == "home" else 0)
        for player in players:
            if player.get("office_reserve"):
                value = D(player["vote"])
                total += value;simulated += value
                rows.append({**player,"player_id":None,"matched_name":None,"vt90":None,
                    "bonus_points":0,"simulated_fantasy":rounded(value),"delta":0})
                continue
            pid = assignments.get(player["key"])
            rating = ratings.get(pid) if pid is not None else None
            vote = rating.get(vote_field) if rating else None
            penalty = D(player.get("mantra_penalty") or 0)
            included = rules.get("mantra_penalty_in_fantasy")
            if penalty and included is None:
                issues.append("Indica se il malus Mantra fuori posizione e gia incluso nei fantavoti del file.")
            extra_penalty = D(0) if included else penalty
            if player["vote"] is None or player["fantasy_vote"] is None:
                issues.append("Conferma voto base o bonus della lega per " + player["name"] + ".")
                if player["fantasy_vote"] is not None:
                    total += D(player["fantasy_vote"])-extra_penalty
                rows.append({**player,"player_id":pid,"matched_name":rating.get("player") if rating else None,
                             "vt90":rounded(vote) if vote is not None else None,
                             "bonus_points":None,"simulated_fantasy":None,"delta":None})
                continue
            bonus = D(player["fantasy_vote"]) - D(player["vote"])-extra_penalty
            if score_mode=="simulated" and included:
                bonus += D(player.get("mantra_source_penalty") or 0)-penalty
            row = {**player, "player_id": pid, "matched_name": rating.get("player") if rating else None,
                   "vt90": rounded(vote) if vote is not None else None,
                   "bonus_points": rounded(bonus), "simulated_fantasy": None, "delta": None}
            total += D(player["fantasy_vote"])-extra_penalty
            row["event_bonus_points"] = rounded(bonus+(D(player["mantra_source_penalty"]) if included and player.get("mantra_source_penalty") is not None else penalty))
            if score_mode=="simulated" and included:
                row["event_bonus_points"] = rounded(bonus+penalty)
            for field, event_keys in [("attack_event",("gol_totali","assist_totali","rigori_sbagliati")),
                                      ("has_cards",("ammonizioni","espulsioni_totali"))]:
                value = player.get(field)
                data = rating.get("inputs",{}) if rating else {}
                if value is None and all(data.get(key) is not None for key in event_keys):
                    value = any(float(data[key])>0 for key in event_keys)
                row[field] = value
            if pid is None:
                issues.append("Associa " + player["name"] + " a un calciatore.")
            else:
                chosen.append(pid)
            if rules.get("game_mode")!="mantra" and rating and rating.get("classic_role") and rating["classic_role"].upper() != player["role"] and not player.get("association_confirmed"):
                issues.append("Ruolo non coerente per " + player["name"] + ".")
            if vote is None and score_mode!="original":
                issues.append("VT90 non disponibile per " + player["name"] + ": nessuna sostituzione automatica per dati mancanti.")
            elif rating and rating.get("provisional") and score_mode!="original":
                issues.append("Partita non conclusa per " + player["name"] + ".")
            elif vote is not None:
                fantasy = D(vote) + bonus
                simulated += fantasy
                row["simulated_fantasy"] = rounded(fantasy)
                row["delta"] = rounded(fantasy-(D(player["fantasy_vote"])-extra_penalty))
                all_deltas.append({"name":player["name"],"original_vote":player["vote"],
                                  "vt90":rounded(vote),"delta":row["delta"],"team":team["name"]})
            rows.append(row)
        if any(count > 1 for count in Counter(chosen).values()):
            issues.append("Lo stesso calciatore è stato associato a più posti.")
        total += advantage
        team_result = {"name":team["name"],"formation":lineup["formation"],"initial_formation":team["formation"],
                       "declared_formation":team.get("declared_formation"),"original_total":rounded(total),
                       "declared_total":team.get("total"),"original_goals":goals(total,rules["first_goal"],rules["goal_interval"]),
                       "_simulated_subtotal":simulated+advantage,
                       "simulated_total":rounded(simulated+advantage) if not issues else None,
                       "simulated_goals":goals(simulated+advantage,rules["first_goal"],rules["goal_interval"]) if not issues else None,
                       "players":rows,"substitutions":substitutions,"short_team":short_team,"rated":sum(r["vt90"] is not None for r in rows),
                       "real_player_count":lineup["real_player_count"],"office_reserve_count":lineup["office_reserve_count"],
                       "scoring_count":lineup["scoring_count"],
                       "lineup_review":review_lineup(team,lineup,ratings,assignments,vote_field)}
        team_result.update(captain_key=team.get("captain_key"),vice_captain_key=team.get("vice_captain_key"))
        result[side] = team_result
        side_issues[side] = issues
    empty_mods = lambda: {side:{"points":D(0),"items":[],"issues":[]} for side in ("home","away")}
    original_mods = modifiers(result,rules,"vote") if score_mode!="simulated" else empty_mods()
    simulated_mods = modifiers(result,rules,"vt90") if score_mode!="original" else empty_mods()
    for side in ("home","away"):
        source,team = fixture[side],result[side]
        original_extra, simulated_extra = D(source.get("original_adjustment") or 0),D(source.get("simulated_adjustment") or 0)
        team["original_modifier_total"] = rounded(original_mods[side]["points"]+original_extra)
        team["simulated_modifier_total"] = rounded(simulated_mods[side]["points"]+simulated_extra)
        team["modifier_details"] = {"original":original_mods[side]["items"],"simulated":simulated_mods[side]["items"],
                                    "original_manual":float(original_extra),"simulated_manual":float(simulated_extra)}
        total = D(team["original_total"])+original_mods[side]["points"]+original_extra
        simulated = team.pop("_simulated_subtotal")+simulated_mods[side]["points"]+simulated_extra
        issues = side_issues[side]+original_mods[side]["issues"]+simulated_mods[side]["issues"]
        if source.get("total") is not None and abs(total-D(source["total"]))>D(".01"):
            issues.append(f"Totale originale non ricostruito: {rounded(total)} invece di {source['total']}. Verifica sostituzioni, fattore campo e modificatori.")
        team.update(original_total=rounded(total),original_goals=goals(total,rules["first_goal"],rules["goal_interval"]),
                    simulated_total=rounded(simulated) if not issues else None,
                    simulated_goals=goals(simulated,rules["first_goal"],rules["goal_interval"]) if not issues else None)
        result["issues"].extend(team["name"]+": "+issue for issue in dict.fromkeys(issues))
    actual = [result["home"]["original_goals"], result["away"]["original_goals"]]
    if fixture.get("original_score") is not None and actual != fixture["original_score"]:
        result["issues"].append("Le soglie scelte non ricostruiscono il risultato del file. Verifica soglia primo gol e intervallo.")
    result["complete"] = not result["issues"]
    if result["complete"]:
        sign = lambda a,b: (a > b)-(a < b)
        result["outcome_changed"] = sign(*actual) != sign(result["home"]["simulated_goals"],result["away"]["simulated_goals"])
        result["badge"] = "RIBALTONE CON VT90!" if result["outcome_changed"] else "ESITO CONFERMATO"
        result["movers"] = sorted(all_deltas,key=lambda row:abs(row["delta"]),reverse=True)[:3]
    else:
        result["badge"] = "SIMULAZIONE DA COMPLETARE"
        result["movers"] = []
    return result


def calculate_fixture(fixture, ratings, assignments, rules):
    from copy import deepcopy
    from app.services.league_vt90_lineup_service import vt90_team, confirmed_vt90_sv, vt90_sv_reason
    simulated_fixture = deepcopy(fixture)
    changed = False
    for side in ("home","away"):
        simulated_fixture[side] = vt90_team(fixture[side],ratings,assignments)
        original = resolve_lineup(fixture[side],**lineup_options(rules))
        simulated = resolve_lineup(simulated_fixture[side],**lineup_options(rules))
        signature = lambda lineup: [(p["key"],p.get("mantra_position"),p.get("mantra_penalty")) for p in lineup["players"]]
        changed = changed or signature(original)!=signature(simulated)
    if not changed:
        report = _calculate_fixture(fixture,ratings,assignments,rules)
    else:
        original_report = _calculate_fixture(fixture,ratings,assignments,rules,score_mode="original")
        for side in ("home","away"):
            simulated_fixture[side]["total"] = None
            if rules.get("game_mode")=="mantra" and rules.get("mantra_penalty_in_fantasy"):
                source_penalties = {p["key"]:p.get("mantra_penalty") or 0 for p in original_report[side]["players"]}
                for player in simulated_fixture[side]["players"]:
                    if player.get("mantra_source_penalty") is None:
                        player["mantra_source_penalty"] = source_penalties.get(player["key"],0)
        simulated_fixture["original_score"] = None
        report = _calculate_fixture(simulated_fixture,ratings,assignments,rules,score_mode="simulated")
        report["original_score"] = fixture.get("original_score")
        report["issues"] = list(dict.fromkeys(original_report["issues"]+report["issues"]))
        for side in ("home","away"):
            team,original = report[side],original_report[side]
            for field in ("original_total","declared_total","original_goals","original_modifier_total"):
                team[field] = original[field]
            team["original_players"] = original["players"]
            team["original_substitutions"] = original["substitutions"]
            team["original_short_team"] = original["short_team"]
            team["original_formation"] = original["formation"]
            team["modifier_details"]["original"] = original["modifier_details"]["original"]
            team["modifier_details"]["original_manual"] = original["modifier_details"]["original_manual"]
            source_review = {r["key"]:r for r in original["lineup_review"]}
            for row in team["lineup_review"]:
                source = source_review[row["key"]]
                row.update(appearance=source["appearance"],
                           original_counted=source["counted"],
                           original_lineup_status=source["lineup_status"],
                           original_replaced_by=source["replaced_by"],
                           original_entered_for=source["entered_for"])
            for sub in team["substitutions"]:
                rating = ratings.get(assignments.get(sub["out_key"]),{})
                if confirmed_vt90_sv(rating):
                    sub["reason"] = "vt90_sv"
                    sub["sv_reason"] = vt90_sv_reason(rating)
        report["complete"] = not report["issues"]
        if report["complete"]:
            sign = lambda a,b:(a>b)-(a<b)
            report["outcome_changed"] = sign(report["home"]["original_goals"],report["away"]["original_goals"])!=sign(report["home"]["simulated_goals"],report["away"]["simulated_goals"])
            report["badge"] = "RIBALTONE CON VT90!" if report["outcome_changed"] else "ESITO CONFERMATO"
        else:
            report["badge"] = "SIMULAZIONE DA COMPLETARE"
            report["movers"] = []
    report["lineup_policy"] = "confirmed_vt90_sv_v2"
    report["separate_vt90_lineup"] = changed
    for side in ("home","away"):
        for row in report[side]["lineup_review"]:
            rating = ratings.get(assignments.get(row["key"]),{})
            if confirmed_vt90_sv(rating):
                row["vt90_sv_reason"] = vt90_sv_reason(rating)
                if row["bench"] and not row["counted"]:
                    row["lineup_status"] = "reserve_without_vt90"
    return report
