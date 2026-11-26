"""Global filtering and ordering precede slicing a snapshot."""
import json
import re
from functools import cmp_to_key

ROLE_RANKS = {"goalkeeper": 0, "portiere": 0, "defender": 1, "difensore": 1,
              "midfielder": 2, "centrocampista": 2, "forward": 3, "attaccante": 3}


def role_group(position):
    value = (position or "").lower()
    for group, aliases in {
        "goalkeeper": ("goalkeeper", "portiere", "gk", "g"),
        "defender": ("defender", "difensore", "df", "d"),
        "midfielder": ("midfielder", "centrocampista", "mf", "m", "c"),
        "forward": ("forward", "attaccante", "fw", "f", "a"),
    }.items():
        if value in aliases:
            return group
    return value


def sort_rows(rows, rules):
    def value(row, field):
        field = "average_rating" if field == "rating" and "average_rating" in row else field
        item = row
        for part in field.split("."):
            item = item.get(part) if isinstance(item, dict) else None
        return ROLE_RANKS.get(role_group(item), 99) if field == "position" else item

    def natural(item):
        return [(0, int(part)) if part.isdigit() else (1, part.casefold())
                for part in re.split(r"(\d+)", str(item))]

    def compare(left, right):
        for rule in rules:
            a, b = value(left, rule["field"]), value(right, rule["field"])
            if a is None or b is None:
                if a is None and b is None:
                    continue
                return 1 if a is None else -1
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                delta = (a > b) - (a < b)
            else:
                na, nb = natural(a), natural(b)
                delta = (na > nb) - (na < nb)
            if delta:
                return delta if rule["order"] == "asc" else -delta
        a, b = natural(left.get("player", "")), natural(right.get("player", ""))
        return (a > b) - (a < b)
    return sorted(rows, key=cmp_to_key(compare))


def parse_sort_rules(raw, allowed):
    try:
        rules = json.loads(raw)
    except (ValueError, TypeError) as error:
        raise ValueError("Ordinamento non valido.") from error
    if not isinstance(rules, list) or len(rules) > 12:
        raise ValueError("Indica al massimo 12 criteri di ordinamento.")
    result = []
    for rule in rules:
        if (not isinstance(rule, dict) or rule.get("field") not in allowed
                or rule.get("order") not in {"asc", "desc"}):
            raise ValueError("Criterio di ordinamento non valido.")
        if not any(item["field"] == rule["field"] for item in result):
            result.append({"field": rule["field"], "order": rule["order"]})
    return result


def result_page(rows, page=None, page_size=40, position=None, played_only=False):
    if page is None:
        return rows
    if page_size not in {30, 40}:
        raise ValueError("Scegli 30 o 40 risultati per pagina.")
    if position:
        rows = [row for row in rows if role_group(row.get("position")) == position]
    if played_only:
        rows = [row for row in rows if (row.get("minutes") or 0) > 0]
    total = len(rows)
    start = (page - 1) * page_size
    return {"rows": rows[start:start + page_size], "total": total, "page": page,
            "page_size": page_size, "pages": (total + page_size - 1) // page_size}
