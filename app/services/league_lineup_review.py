"""Explain the imported starters and bench without changing scoring or substitution rules."""
from app.services.league_substitution_service import has_original_vote


def review_lineup(team, lineup, ratings, assignments, vote_field):
    selected_rows = {p["key"]:p for p in lineup["players"]}
    selected = set(selected_rows)
    incoming = {s["in_key"]:s for s in lineup["substitutions"]}
    outgoing = {s["out_key"]:s for s in lineup["substitutions"]}
    office = {p["replaces_key"]:p for p in lineup["players"] if p.get("office_reserve")}
    result = []
    order = {False:0,True:0}
    for player in team["players"]:
        key,bench = player["key"],player["bench"]
        order[bench] += 1
        appearance = player.get("appearance","played" if has_original_vote(player) else "sv")
        counted = key in selected
        status = ("substitute" if bench else "starter") if counted else (
            "unused_reserve" if bench and has_original_vote(player) else
            "reserve_without_vote" if bench else "without_replacement")
        if appearance=="unknown":
            status = "unknown"
        if key in outgoing:
            status = "replaced"
        elif key in office:
            status = "office_replaced"
        pid = assignments.get(key)
        rating = ratings.get(pid,{})
        result.append({**player,"order":order[bench],"appearance":appearance,"player_id":pid,
            "matched_name":rating.get("player"),"vt90":rating.get(vote_field),"counted":counted,
            "mantra_position":selected_rows.get(key,{}).get("mantra_position"),
            "mantra_penalty":selected_rows.get(key,{}).get("mantra_penalty"),
            "lineup_status":status,"entered_for":incoming.get(key,{}).get("out"),
            "replaced_by":outgoing.get(key,{}).get("in") or office.get(key,{}).get("name")})
    return result
