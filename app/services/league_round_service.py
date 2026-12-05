"""Local calendar defaults, independent from the availability of calculated votes."""
from datetime import datetime, timedelta, timezone
import re
from sqlalchemy import text
from app.database.connection import engine


FINISHED = {"ft", "aet", "pen", "finished", "completed", "after_extra_time", "after_penalties"}


def round_defaults(season, vote_rounds):
    with engine.connect() as c:
        rows = c.execute(text("""SELECT d.payload,m.status AS local_status
            FROM api_football_datasets d LEFT JOIN matches m ON m.id=d.local_match_id
            WHERE d.season=:season AND d.league_id=135 AND d.kind='fixture'"""),
            {"season":season}).mappings().all()
    return summarize_rounds(rows, vote_rounds)


def summarize_rounds(rows, vote_rounds, now=None):
    now = now or datetime.now(timezone.utc)
    grouped = {}
    for row in rows:
        payload = row["payload"]
        number = re.search(r"(\d+)$", payload.get("league", {}).get("round", ""))
        if not number or not 1 <= int(number[1]) <= 38:
            continue
        fixture = payload.get("fixture", {})
        try:
            kickoff = datetime.fromisoformat(fixture["date"].replace("Z", "+00:00"))
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=timezone.utc)
        except (KeyError, ValueError, TypeError):
            continue
        status = str(row.get("local_status") or "").casefold()
        remote = str(fixture.get("status", {}).get("short") or "").casefold()
        # De-duplicate providers/snapshots by the external fixture ID.
        grouped.setdefault(int(number[1]), {})[fixture.get("id", str(kickoff))] = (
            kickoff, status in FINISHED or remote in FINISHED, remote)
    elapsed, completed = [], []
    for number, matches in grouped.items():
        values = list(matches.values())
        if len(values) >= 10 and all(done for _, done, _ in values):
            completed.append(number)
        if len(values) >= 10 and all(date + timedelta(hours=3) <= now for date, _, _ in values):
            elapsed.append(number)
    latest_completed = max(completed, default=None)
    suggested = max(elapsed, default=latest_completed)
    if suggested is None:
        suggested = max(vote_rounds, default=None)
    latest_rated = max(vote_rounds, default=None)
    warning = None
    if suggested is not None and suggested not in vote_rounds:
        warning = (f"Giornata {suggested}: voti VT90 non ancora disponibili. "
                   "Il calendario o le statistiche locali devono essere aggiornati. "
                   "Puoi cambiare giornata per confrontare una partita precedente.")
    return {"default_round":suggested,"latest_completed_round":latest_completed,
            "latest_rated_round":latest_rated,"round_notice":warning,
            "default_label":"Ultima giornata in calendario trascorsa" if suggested != latest_completed
                else "Ultima giornata conclusa"}
