"""Calculate original and VT90 modifiers separately, with explicit event uncertainty."""
from decimal import Decimal
from itertools import combinations
from app.services.league_mantra_service import parse_roles, DEFENDERS, DEFENSIVE

D = lambda value: Decimal(str(value))


def table_value(value, bands):
    choices = [b for b in bands if D(value) >= D(b["minimum"])]
    return D(choices[-1]["points"]) if choices else D(0)


def modifiers(teams, rules, vote_field):
    settings = rules.get("modifiers", {})
    result = {side: {"points":D(0),"items":[],"issues":[]} for side in ("home","away")}
    def add(source,kind,value,target="self",detail=None):
        recipient = source if target=="self" else ("away" if source=="home" else "home")
        result[recipient]["points"] += value
        result[recipient]["items"].append({"kind":kind,"from_side":source,"points":float(value),"detail":detail})
    def issue(side,text):
        result[side]["issues"].append(text)
    for side in ("home","away"):
        team = teams[side]
        players = [p for p in team["players"] if not p.get("office_reserve")]
        valid = [p for p in players if p.get(vote_field) is not None]
        by_role = lambda role: [p for p in valid if p["role"]==role]
        full = len(valid)==11
        for kind in ("defense","goalkeeper","attack","performance","d_factor","captain"):
            config = settings.get(kind,{})
            if not config.get("enabled"):
                continue
            bands, target = config.get("bands",[]), config.get("target","self")
            if kind=="defense":
                defenders, keepers = by_role("D"), by_role("P")
                with_keeper = config.get("include_goalkeeper",True)
                if len(defenders)<4 or with_keeper and not keepers:
                    continue
                chosen = sorted(defenders,key=lambda p:D(p[vote_field]),reverse=True)[:3 if with_keeper else 4]
                if with_keeper:
                    chosen += keepers[:1]
                average = sum((D(p[vote_field]) for p in chosen),D(0))/len(chosen)
                add(side,kind,table_value(average,bands),target,float(average))
            elif kind=="goalkeeper":
                if by_role("P"):
                    value = by_role("P")[0][vote_field]
                    add(side,kind,table_value(value,bands),target,value)
            elif kind=="attack":
                points = D(0)
                for player in by_role("A"):
                    if D(player[vote_field])<6:
                        continue
                    if player.get("attack_event") is None:
                        issue(side,"Conferma gol/assist/rigori sbagliati di "+player["name"]+" per il modificatore attacco.")
                    elif player["attack_event"] is False:
                        points += table_value(player[vote_field],bands)
                add(side,kind,points,target)
            elif kind=="performance" and full:
                sufficient = sum(D(p[vote_field])>=6 for p in valid)
                add(side,kind,table_value(sufficient,bands),target,sufficient)
            elif kind=="d_factor":
                eligible = [p for p in valid if set(parse_roles(p.get("mantra_roles"))) & DEFENSIVE]
                packages = [group for group in combinations(eligible,5)
                            if sum(bool(set(parse_roles(p.get("mantra_roles")))&DEFENDERS) for p in group)>=3]
                if not packages:
                    continue
                chosen = list(max(packages,key=lambda group:sum(D(p[vote_field]) for p in group)))
                if config.get("include_goalkeeper",True):
                    keepers = [p for p in valid if "POR" in parse_roles(p.get("mantra_roles"))]
                    if not keepers:
                        continue
                    chosen += keepers[:1]
                average = sum((D(p[vote_field]) for p in chosen),D(0))/len(chosen)
                add(side,kind,table_value(average,bands),target,float(average))
            elif kind=="captain":
                captain = team.get("captain_key")
                vice = team.get("vice_captain_key")
                source_keys = {p["key"] for p in team.get("lineup_review",players)}
                if not captain or captain not in source_keys or vice and vice not in source_keys or captain==vice:
                    issue(side,"Scegli un capitano e un eventuale vice distinti tra i calciatori della squadra.")
                    continue
                chosen = next((p for key in (captain,vice) for p in players if p["key"]==key),None)
                if chosen is None:
                    continue
                if chosen.get(vote_field) is None:
                    issue(side,"Voto da verificare per il capitano "+chosen["name"]+".")
                    continue
                value = table_value(chosen[vote_field],bands)
                if settings.get("captain_double_bonus"):
                    if (rules.get("game_mode")=="mantra" and rules.get("mantra_penalty_in_fantasy")
                            and any(p.get("mantra_penalty") for p in players)
                            and chosen.get("mantra_source_penalty") is None):
                        issue(side,"Indica il malus Mantra gia incluso nel FV di "+chosen["name"]+" per raddoppiare solo i bonus del capitano.")
                    if chosen.get("bonus_points") is None:
                        issue(side,"Bonus del capitano da verificare.")
                    else:
                        value += D(chosen.get("event_bonus_points",chosen["bonus_points"]))
                add(side,kind,value,target,chosen["name"])
        if settings.get("fair_play") and full:
            if any(p.get("has_cards") is True for p in valid):
                add(side,"fair_play",D(0))
            elif any(p.get("has_cards") is None for p in valid):
                issue(side,"Conferma i cartellini dei calciatori per il fattore Fair Play.")
            else:
                add(side,"fair_play",D(settings.get("fair_play_points",1)))
        config = settings.get("formation",{})
        if config.get("enabled") and full:
            add(side,"formation",D(config.get("values",{}).get(team["formation"],0)),detail=team["formation"])
    config = settings.get("midfield",{})
    if config.get("enabled"):
        units = {s:[p for p in teams[s]["players"] if p["role"]=="C" and not p.get("office_reserve")]
                 for s in ("home","away")}
        count = max(map(len,units.values()))
        sums = {}
        for side in units:
            if any(p.get(vote_field) is None for p in units[side]):
                issue(side,"Voti mancanti per il modificatore centrocampo.")
            sums[side] = sum((D(p[vote_field]) for p in units[side] if p.get(vote_field) is not None),D(0))
            sums[side] += D(config.get("missing_vote",5))*(count-len(units[side]))
        delta = sums["home"]-sums["away"]
        bands = [b for b in config.get("bands",[]) if abs(delta)>=D(b["minimum"])]
        if delta and bands:
            winner,loser = ("home","away") if delta>0 else ("away","home")
            add(winner,"midfield",D(bands[-1]["winner"]),detail=float(abs(delta)))
            add(loser,"midfield",D(bands[-1]["loser"]),detail=float(abs(delta)))
    return result
