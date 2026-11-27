"""Explain source selections without inventing published replacement pairings."""
from app.services.probable_player_names import normal, player_aliases


def _groups(formation, players):
    try:
        lines = [int(n) for n in formation.split("-")]
    except (AttributeError, ValueError):
        return {}
    if len(players) != 11 or len(lines) < 3 or sum(lines) != 10:
        return {}
    roles = ["goalkeeper"] + ["defender"] * lines[0]
    roles += ["midfielder"] * sum(lines[1:-1]) + ["forward"] * lines[-1]
    return {normal(p["player"]): role for p, role in zip(players, roles)}


def annotate_source_choices(team, rows):
    reference = team.get("starters") or []
    all_rows = rows + [("_reference", 0, {"starters": reference})]
    aliases = player_aliases(all_rows)

    def key(value):
        value = normal(value)
        seen = set()
        while value in aliases and value not in seen:
            seen.add(value)
            value = aliases[value]
        return value

    reference_ids = {key(p["player"]) for p in reference}
    reference_groups = {key(n): g for n, g in _groups(team.get("formation"), reference).items()}
    seen_sources = set()
    for source, weight, selection in sorted(rows, key=lambda r: -r[1]):
        if source in seen_sources:
            continue
        seen_sources.add(source)
        starters = selection.get("starters") or []
        own = {key(p["player"]): p for p in starters}
        signals = {key(p["player"]): p for p in selection.get("signals", [])}
        own_groups = {key(n): g for n, g in _groups(selection.get("formation"), starters).items()}
        removed, added = reference_ids - own.keys(), own.keys() - reference_ids
        for player in reference:
            identity = key(player["player"])
            item = own.get(identity) or signals.get(identity)
            details = player.setdefault("source_details", {})
            detail = details.get(source)
            if detail is None:
                published = item.get("published_probability", item.get("probability")) if item else None
                status = item.get("status", "starter") if item else "not_selected"
                detail = {"status": "published" if published is not None else status,
                          "value": published, "published_probability": published,
                          "estimated": published is None, "weight": weight}
                details[source] = detail
            detail["selection_status"] = "starter" if identity in own else item.get("status", "not_selected") if item else "not_selected"
            detail["alternatives"] = []
            for ballot in selection.get("ballots", []):
                first, second = key(ballot.get("first", "")), key(ballot.get("second", ""))
                if identity not in (first, second):
                    continue
                other = second if identity == first else first
                raw_name = ballot.get("second") if identity == first else ballot.get("first")
                chance = ballot.get("second_probability") if identity == first else ballot.get("first_probability")
                alternative = own.get(other) or signals.get(other) or {"player": raw_name}
                detail["alternatives"].append({"player": alternative["player"],
                    "published_probability": chance if chance is not None else alternative.get("published_probability"),
                    "selection_status": "starter" if other in own else "ballot", "basis": "published_ballot"})
            if detail["alternatives"] or identity in own:
                continue
            replacement = None
            if identity in removed and len(removed) == len(added) == 1:
                replacement = next(iter(added))
            elif identity in removed and identity in reference_groups:
                role = reference_groups[identity]
                ref_role = {n for n, r in reference_groups.items() if r == role}
                own_role = {n for n, r in own_groups.items() if r == role}
                missing, extra = ref_role - own_role, own_role - ref_role
                if len(ref_role) == len(own_role) and missing == {identity} and len(extra) == 1:
                    candidate = next(iter(extra))
                    if candidate in added:
                        replacement = candidate
            if replacement:
                alternative = own[replacement]
                detail["alternatives"].append({"player": alternative["player"],
                    "published_probability": alternative.get("published_probability", alternative.get("probability")),
                    "selection_status": "starter", "basis": "lineup_difference"})
    return team
