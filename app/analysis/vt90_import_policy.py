"""Local, idempotent policy for source counters and special-event proposals."""
from copy import deepcopy
from math import isfinite

POLICY_VERSION = "sofa-special-v2"
AUTO_CODES = {"ERR_PORTIERE_GOL", "ERR_MOVIMENTO_GOL",
              "RIGORE_CAUSATO_GOL", "RIGORE_CAUSATO_NO_GOL"}
RETIRED_FIELDS = {"bigChanceMissed", "errorLeadToAShot", "clearanceOffLine"}
ACTIVE_FIELDS = {"errorLeadToAGoal", "penaltyConceded"}


def counter(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not isfinite(value) or value < 0 or value > 30 or int(value) != value:
        return None
    return int(value)


def confirmed_penalty(fact):
    evidence = fact.get("penalty") or {}
    outcome = evidence.get("outcome")
    return (outcome in {"goal", "not_goal"}
            and (evidence.get("id") is not None or evidence.get("minute") is not None)
            and fact.get("code") == ("RIGORE_CAUSATO_GOL" if outcome == "goal"
                                    else "RIGORE_CAUSATO_NO_GOL"))


def normalize_fixture(fixture):
    """Also filters old persisted facts: cache reuse cannot restore retired events."""
    result = deepcopy(fixture)
    facts, missed, seen = [], {}, set()
    for item in result.get("big_chances", []):
        count = counter(item.get("count"))
        if count is not None:
            missed[item["source_player_id"]] = {**item, "count": count}
    for fact in result.get("facts", []):
        count = counter(fact.get("raw_count"))
        if fact.get("stat_key") == "bigChanceMissed" and count is not None:
            pid = fact["source_player_id"]
            previous = missed.get(pid, {})
            missed[pid] = {key: fact.get(key) for key in
                           ("source_player_id", "player_name", "team")}
            missed[pid]["count"] = max(count, previous.get("count", 0))
        if fact.get("stat_key") not in ACTIVE_FIELDS or not count:
            continue
        if fact.get("code") not in AUTO_CODES:
            continue
        if fact["stat_key"] == "penaltyConceded" and not confirmed_penalty(fact):
            continue
        identity = (fact["source_player_id"], fact["code"])
        if identity in seen:
            continue
        seen.add(identity)
        facts.append({**fact, "occurrence": 1})
    result.update(facts=facts, big_chances=list(missed.values()),
                  policy_version=POLICY_VERSION)
    return result
