"""Classico substitutions in bench order, optional module changes and office reserves."""
from collections import Counter

STANDARD_FORMATIONS = ("3-4-3","3-5-2","4-3-3","4-4-2","4-5-1","5-3-2","5-4-1")


def has_original_vote(player):
    return player.get("appearance")=="played" if "appearance" in player else player.get("vote") is not None


def lineup_options(rules):
    return {key:rules[key] for key in ["max_substitutions","substitution_mode","allowed_formations",
        "office_reserve_mode","office_goalkeeper_vote","office_outfield_vote","game_mode","mantra_substitution_mode"] if key in rules}


def resolve_lineup(team,max_substitutions=3,substitution_mode="traditional",allowed_formations=None,
                   office_reserve_mode="off",office_goalkeeper_vote=3,office_outfield_vote=4,
                   game_mode="classic",mantra_substitution_mode="basic",mantra_bench_limit=12):
    if game_mode == "mantra":
        from app.services.league_mantra_service import resolve_mantra
        return resolve_mantra(team,max_substitutions,mantra_substitution_mode,
                             office_reserve_mode,office_goalkeeper_vote,office_outfield_vote,mantra_bench_limit=mantra_bench_limit)
    starters = [dict(p) for p in team["players"] if not p["bench"]]
    bench = [p for p in team["players"] if p["bench"]]
    slots = list(starters)
    holes = [i for i,p in enumerate(starters) if p["role"] in {"P","D","C","A"}
             and p.get("appearance")!="unknown" and not has_original_vote(p)]
    counts = Counter(p["role"] for p in starters)
    allowed = set(allowed_formations or STANDARD_FORMATIONS)
    used, substitutions, issues = set(), [], []
    def formation(values):
        return "-".join(str(values[r]) for r in ["D","C","A"])
    initial_formation = formation(counts)
    if substitution_mode!="traditional" and initial_formation not in allowed:
        issues.append("Il modulo iniziale "+initial_formation+" non è fra i moduli consentiti scelti.")
    for p in starters:
        if p["role"] not in {"P","D","C","A"}:
            issues.append("Ruolo da verificare per "+p["name"]+".")
        if p.get("appearance")=="unknown":
            issues.append("Presenza del voto da verificare per "+p["name"]+".")

    def target(incoming,same_role):
        ordered = sorted(holes,key=lambda i:(starters[i]["role"]!=incoming["role"],i))
        for index in ordered:
            outgoing = starters[index]
            # Goalkeepers can only replace goalkeepers, regardless of module settings.
            if (outgoing["role"]=="P") != (incoming["role"]=="P"):
                continue
            if same_role and outgoing["role"]!=incoming["role"]:
                continue
            changed = counts.copy()
            changed[outgoing["role"]] -= 1
            changed[incoming["role"]] += 1
            if not same_role and formation(changed) not in allowed:
                continue
            return index,changed
        return None

    phases = [True] if substitution_mode=="traditional" else [True,False] if substitution_mode=="hybrid" else [False]
    for same_role in phases:
        while holes and len(substitutions)<max_substitutions:
            chosen = None
            for incoming in bench:
                if incoming["key"] in used or not has_original_vote(incoming):
                    continue
                replacement = target(incoming,same_role)
                if replacement is not None:
                    chosen = incoming,replacement
                    break
            if chosen is None:
                break
            incoming,(index,changed) = chosen
            outgoing = starters[index]
            before = formation(counts)
            counts = changed
            slots[index] = dict(incoming)
            used.add(incoming["key"]);holes.remove(index)
            substitutions.append({"out":outgoing["name"],"in":incoming["name"],"out_key":outgoing["key"],"in_key":incoming["key"],"role":incoming["role"],
                "out_role":outgoing["role"],"in_role":incoming["role"],
                "formation_before":before,"formation_after":formation(counts)})
    real_substitutions = len(substitutions)
    office_count = 0
    for index in list(holes):
        within_limit = real_substitutions+office_count<max_substitutions
        use_office = (office_reserve_mode=="unlimited" or
                      office_reserve_mode=="standard" and within_limit or
                      office_reserve_mode=="unique" and office_count==0 and within_limit or
                      office_reserve_mode=="unique_extra" and office_count==0)
        if not use_office:
            continue
        outgoing = starters[index]
        value = office_goalkeeper_vote if outgoing["role"]=="P" else office_outfield_vote
        slots[index] = {"key":"office-"+outgoing["key"],"name":"Riserva d’ufficio ("+outgoing["role"]+")",
            "role":outgoing["role"],"bench":False,"appearance":"played","vote":value,"fantasy_vote":value,
            "office_reserve":True,"replaces":outgoing["name"],"replaces_key":outgoing["key"]}
        office_count += 1
        holes.remove(index)
    short_team = []
    for index in holes:
        reason = "limite sostituzioni raggiunto" if real_substitutions>=max_substitutions else "nessuna riserva valida"
        short_team.append(starters[index]["name"]+" ("+starters[index]["role"]+"): "+reason+".")
    players = [player for i,player in enumerate(slots) if i not in holes]
    players.sort(key=lambda player:{"P":0,"D":1,"C":2,"A":3}.get(player["role"],4))
    return {"players":players,"substitutions":substitutions,"issues":issues,"short_team":short_team,
        "formation":formation(counts),"initial_formation":initial_formation,
        "real_player_count":len(players)-office_count,"office_reserve_count":office_count,
        "scoring_count":len(players)}
