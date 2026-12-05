"""Mantra role allocation and block substitutions.

Rules reference: https://www.fantacalcio.it/regolamenti/sistema-mantra
Slot compatibility verified against the per-schema table linked there.
No statistical vote is used to decide an original substitution.
"""
import re
from itertools import combinations
from functools import lru_cache

ROLES = ("POR", "DD", "DS", "DC", "B", "E", "M", "C", "T", "W", "A", "PC")
FORMATIONS = {
    "3-4-3": "POR DC DC DC/B E M/C C E W/A A/PC W/A",
    "3-4-1-2": "POR DC DC DC/B E M/C C E T A/PC A/PC",
    "3-4-2-1": "POR DC DC DC/B E M M/C E/W T T/A A/PC",
    "3-5-2": "POR DC DC DC/B E M M/C C E/W A/PC A/PC",
    "3-5-1-1": "POR DC DC DC/B E/W M M C E/W T/A A/PC",
    "4-3-3": "POR DS DC DC DD M M/C C W/A A/PC W/A",
    "4-3-1-2": "POR DS DC DC DD M M/C C T T/A/PC A/PC",
    "4-4-2": "POR DS DC DC DD E M/C C E/W A/PC A/PC",
    "4-1-4-1": "POR DS DC DC DD M C/T T E/W W A/PC",
    "4-4-1-1": "POR DS DC DC DD E/W M C E/W T/A A/PC",
    "4-2-3-1": "POR DS DC DC DD M M/C W/T T W/A A/PC",
}
FORMATIONS = {key: tuple(value.split()) for key, value in FORMATIONS.items()}
DEFENDERS = {"DD", "DS", "DC", "B"}
DEFENSIVE = DEFENDERS | {"E", "M"}
ADAPTED = {
    "POR": set(), "DC": {"DD", "DS", "B"}, "DC/B": {"DD", "DS"},
    "DD": {"DS", "DC", "B"}, "DS": {"DD", "DC", "B"},
    "E": DEFENDERS | {"M"}, "M": DEFENDERS | {"E"},
    "M/C": DEFENDERS | {"E"}, "C": DEFENDERS | {"E", "M"},
    "E/W": DEFENDERS | {"M", "C", "T"},
    "W/A": DEFENDERS | {"E", "M", "C", "T"},
    "T": DEFENDERS | {"E", "M", "C", "W"},
    "T/A": DEFENDERS | {"E", "M", "C", "W"},
    "T/A/PC": DEFENDERS | {"E", "M", "C", "W"},
    "A/PC": DEFENDERS | {"E", "M", "C", "T", "W"},
    "C/T": DEFENDERS | {"E", "M"}, "W": DEFENDERS | {"E", "M", "C"},
    "W/T": DEFENDERS | {"E", "M", "C"},
}
INITIAL_FORBIDDEN = {
    "DC": {"DD", "DS", "B"}, "DC/B": {"DD", "DS"},
    "DD": {"DS", "B"}, "DS": {"DD", "B"}, "M": {"E"},
    "E": {"M"}, "T": {"W"},
}
IMPOSSIBLE = 1000


def parse_roles(value):
    if isinstance(value, (list, tuple)):
        tokens = [str(v).strip().upper() for v in value]
    else:
        tokens = re.findall(r"[A-Z]+", str(value or "").upper())
    if not tokens or any(t not in ROLES for t in tokens) or ("POR" in tokens and len(set(tokens))>1):
        return ()
    return tuple(role for role in ROLES if role in tokens)


def classic_role(roles):
    roles = set(parse_roles(roles))
    if "POR" in roles:
        return "P"
    if roles & DEFENDERS:
        return "D"
    if roles & {"E", "M", "C", "T", "W"}:
        return "C"
    return "A"


def slot_cost(roles, slot, formation, initial=False):
    candidates = []
    for role in parse_roles(roles):
        if role in slot.split("/"):
            candidates.append(0)
        elif (role in ADAPTED.get(slot, set())
              and not (formation == "4-1-4-1" and (role, slot) in {("T", "E/W"), ("W", "T")})
              and not (initial and role in INITIAL_FORBIDDEN.get(slot, set()))):
            candidates.append(1)
    return min(candidates, default=IMPOSSIBLE)


def minimum_assignment(costs):
    """Rectangular Hungarian matching, with zero-cost vacancies as dummy players."""
    n = len(costs[0]) if costs else 0
    if len(costs) > n:
        return None
    real = len(costs)
    matrix = list(costs) + [[0]*n for _ in range(n-real)]
    u, v, p, way = [0]*(n+1), [0]*(n+1), [0]*(n+1), [0]*(n+1)
    for i in range(1, n+1):
        p[0] = i
        j0 = 0
        mins, used = [IMPOSSIBLE*100]*(n+1), [False]*(n+1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], IMPOSSIBLE*100, 0
            for j in range(1, n+1):
                if not used[j]:
                    cur = matrix[i0-1][j-1]-u[i0]-v[j]
                    if cur < mins[j]:
                        mins[j], way[j] = cur, j0
                    if mins[j] < delta:
                        delta, j1 = mins[j], j
            for j in range(n+1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    mins[j] -= delta
            j0 = j1
            if not p[j0]:
                break
        while j0:
            previous = way[j0]
            p[j0] = p[previous]
            j0 = previous
    assignment = [None]*real
    for j in range(1, n+1):
        if 1 <= p[j] <= real:
            assignment[p[j]-1] = j-1
    total = sum(matrix[i][j] for i,j in enumerate(assignment))
    return (total, tuple(assignment)) if total < IMPOSSIBLE else None


@lru_cache(maxsize=16384)
def allocation(roles, formation, initial=False, fixed=()):
    slots = FORMATIONS.get(formation)
    if not slots:
        return None
    fixed = dict(fixed)
    costs = []
    for i, value in enumerate(roles):
        costs.append([slot_cost(value, slot, formation, initial)
                      if i not in fixed or fixed[i] == j else IMPOSSIBLE
                      for j, slot in enumerate(slots)])
    return minimum_assignment(costs)


def allocate_players(players, formation, initial=False, fixed_slots=False):
    fixed = tuple((i,p["mantra_slot"]) for i,p in enumerate(players)
                  if fixed_slots and p.get("mantra_slot") is not None)
    if any(not 0 <= slot <= 10 for _,slot in fixed) or len({s for _,s in fixed}) != len(fixed):
        return None
    return allocation(tuple("/".join(parse_roles(p.get("mantra_roles"))) for p in players),
                      formation, initial, fixed)


def resolve_mantra(team, max_substitutions=3, mantra_substitution_mode="basic",
                   office_reserve_mode="off", office_goalkeeper_vote=3, office_outfield_vote=4, mantra_bench_limit=12, **unused):
    from app.services.league_substitution_service import has_original_vote
    starters = [dict(p) for p in team["players"] if not p["bench"]]
    bench = [dict(p) for p in team["players"] if p["bench"]]
    original = team["formation"]
    issues, substitutions, short = [], [], []
    def keeper(p):
        return parse_roles(p.get("mantra_roles")) == ("POR",)
    invalid = [p["name"] for p in starters if not parse_roles(p.get("mantra_roles"))]
    if invalid:
        issues.append("Indica i ruoli Mantra per: "+", ".join(invalid)+".")
    if original not in FORMATIONS or len(starters) != 11 or sum(keeper(p) for p in starters) != 1:
        issues.append("Verifica gli 11 titolari, il portiere e il modulo Mantra.")
    for p in starters:
        if p.get("appearance") == "unknown":
            issues.append("Presenza del voto da verificare per "+p["name"]+".")
    initial = allocate_players(starters, original, initial=True, fixed_slots=True) if not invalid else None
    if initial is None:
        issues.append("I ruoli o le posizioni iniziali non sono compatibili con il modulo Mantra.")
    elif initial[0] and not team.get("mantra_lineup_confirmed"):
        issues.append("Conferma le posizioni Mantra iniziali con malus nei dettagli della squadra.")
    current = [p for p in starters if p.get("appearance") == "unknown" or has_original_vote(p)]
    holes = [p for p in starters if p not in current]
    available = [p for p in bench if has_original_vote(p) and parse_roles(p.get("mantra_roles"))]
    missing_keeper = next((p for p in holes if keeper(p)), None)
    if missing_keeper:
        replacement = next((p for p in available if keeper(p)), None)
        if replacement and max_substitutions:
            current.append(replacement)
            substitutions.append({"out":missing_keeper["name"],"in":replacement["name"],
                                  "out_key":missing_keeper["key"],"in_key":replacement["key"],
                                  "role":"POR","out_role":"POR","in_role":"POR"})
            holes.remove(missing_keeper)
    moving_holes = [p for p in holes if not keeper(p)]
    remaining = max(0, max_substitutions-len(substitutions))
    choices = [p for p in available if not keeper(p)]
    # Mantra has twelve bench places. Refuse an unbounded combinatorial input.
    bench_limit = max(1,min(14,int(mantra_bench_limit)))
    if len(bench) > bench_limit:
        issues.append("La panchina Mantra ammette al massimo "+str(bench_limit)+" calciatori.")
        choices = choices[:bench_limit]
    if mantra_substitution_mode == "easy":
        phases = [(False, (original,)), (True, (original,))]
    elif mantra_substitution_mode == "master":
        phases = [(False, tuple(FORMATIONS)), (True, tuple(FORMATIONS))]
    else:
        phases = [(False, (original,)), (False, tuple(FORMATIONS)), (True, tuple(FORMATIONS))]
    best = None
    needs_changes = bool(moving_holes)
    if not needs_changes:
        assigned = allocate_players(current, original, initial=True, fixed_slots=True)
        if assigned is not None:
            best = (assigned[0], (), original, assigned[1])
    else:
        for count in range(min(len(moving_holes),remaining,len(choices)), -1, -1):
            for adapted, modules in phases:
                phase_best = None
                for combination in combinations(range(len(choices)), count):
                    players = current+[choices[i] for i in combination]
                    for module in modules:
                        assigned = allocate_players(players,module)
                        if assigned is None or (not adapted and assigned[0]):
                            continue
                        proposal = (assigned[0], combination, module, assigned[1])
                        if phase_best is None or proposal[:2] < phase_best[:2]:
                            phase_best = proposal
                        if assigned[0] == 0:
                            break
                    if phase_best is not None and not adapted:
                        break
                if phase_best is not None:
                    best = phase_best
                    break
            if best is not None:
                break
    if best is None:
        issues.append("Non trovo una disposizione Mantra valida: verifica ruoli e posizioni.")
        chosen, module, assigned_slots = [], original, ()
    else:
        _, combination, module, assigned_slots = best
        chosen = [choices[i] for i in combination]
    for outgoing,incoming in zip(moving_holes,chosen):
        substitutions.append({"out":outgoing["name"],"in":incoming["name"],
                              "out_key":outgoing["key"],"in_key":incoming["key"],
                              "role":incoming.get("mantra_roles"),"out_role":outgoing.get("mantra_roles"),
                              "in_role":incoming.get("mantra_roles"),"formation_before":original,"formation_after":module})
        holes.remove(outgoing)
    players = current+chosen
    for player, index in zip(players,assigned_slots):
        player["mantra_slot"] = index
        player["mantra_position"] = FORMATIONS[module][index]
        player["mantra_penalty"] = slot_cost(player.get("mantra_roles"),FORMATIONS[module][index],module)
    occupied = {p["mantra_slot"] for p in players if "mantra_slot" in p}
    vacant = [i for i in range(11) if i not in occupied]
    office_count = 0
    for outgoing in holes:
        within = len(substitutions)+office_count < max_substitutions
        use = (office_reserve_mode == "unlimited" or office_reserve_mode == "standard" and within
               or office_reserve_mode == "unique" and office_count == 0 and within
               or office_reserve_mode == "unique_extra" and office_count == 0)
        slot = next((i for i in vacant if (i == 0) == keeper(outgoing)),None)
        if use and slot is not None and module in FORMATIONS:
            value = office_goalkeeper_vote if keeper(outgoing) else office_outfield_vote
            players.append({"key":"office-"+outgoing["key"],"name":"Riserva d’ufficio",
                            "role":"P" if keeper(outgoing) else outgoing["role"],
                            "mantra_roles":"POR" if keeper(outgoing) else FORMATIONS[module][slot],
                            "mantra_slot":slot,"mantra_position":FORMATIONS[module][slot],"mantra_penalty":0,
                            "bench":False,"appearance":"played","vote":value,"fantasy_vote":value,
                            "office_reserve":True,"replaces":outgoing["name"],"replaces_key":outgoing["key"]})
            office_count += 1
            vacant.remove(slot)
        else:
            short.append(outgoing["name"]+": nessuna riserva Mantra valida o limite cambi raggiunto.")
    players.sort(key=lambda p:p.get("mantra_slot",99))
    return {"players":players,"substitutions":substitutions,"issues":issues,"short_team":short,
            "formation":module,"initial_formation":original,"real_player_count":len(players)-office_count,
            "office_reserve_count":office_count,"scoring_count":len(players)}
