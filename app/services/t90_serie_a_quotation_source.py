"""Read-only adapter: Serie A is a benchmark for T90 Leagues, never a write target."""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import text
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.normalization.team_names import canonical_team_name
from app.services.t90_competition_data_service import full_name


def canonical_player_id(player_id, links):
    if player_id is None:
        return None
    seen = set()
    for _ in range(32):
        if player_id in seen:
            raise ValueError("Collegamento identità calciatore non valido.")
        seen.add(player_id)
        target = links.get(player_id)
        if target is None:
            return player_id
        player_id = target
    raise ValueError("Catena identità calciatore troppo lunga.")


def quotation_identity_links(engine):
    # Reuse the same reviewed/evidence-backed links as the league vote reader.
    # This map is read-only: source identities and old imported prices stay intact.
    from app.services.fixture_player_identity_service import fixture_identities
    from app.services.league_player_identities import verified_links
    with engine.connect() as c:
        links = dict(c.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
        providers = list(c.execute(text("SELECT player_id,source,external_id FROM player_external_identities")).mappings())
        providers += list(c.execute(text("""SELECT id AS player_id,external_source AS source,external_id
            FROM players WHERE external_source IN ('fantacalcio','api_football','sofascore','diretta')""")).mappings())
    for source, target in fixture_identities(engine)["links"].items():
        source, target = canonical_player_id(source, links), canonical_player_id(target, links)
        if source != target:
            links[source] = target
    for source, target in verified_links(providers, lambda pid: canonical_player_id(pid, links)).items():
        source, target = canonical_player_id(source, links), canonical_player_id(target, links)
        if source != target:
            links[source] = target
    return links


class T90SerieAQuotationSource:
    league = 135
    def __init__(self, season, engine):
        ApiFootballTeamResolver.season_year(season)
        self.season, self.engine = season, engine
        self.scope = {"league": 135, "season": season}
        self.reference = {}
        self.identity_links = {}

    def data(self):
        with self.engine.connect() as c:
            quotes = [dict(r) for r in c.execute(text("""SELECT DISTINCT ON(q.external_player_id)
                q.*,p.name AS local_name,t.name AS local_team
                FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs ir ON ir.id=q.run_id
                LEFT JOIN players p ON p.id=q.player_id LEFT JOIN teams t ON t.id=p.team_id
                WHERE ir.season=:season ORDER BY q.external_player_id,q.captured_at DESC,q.id DESC"""),
                {"season": self.season}).mappings()]
            records = [dict(r) for r in c.execute(text("""SELECT kind,payload,external_team_id,
                external_player_id,local_player_id,local_match_id,external_fixture_id,imported_at
                FROM api_football_datasets WHERE league_id=135 AND season=:season
                AND kind IN('team','fixture','fixture_detail','player_profile')
                ORDER BY imported_at, id"""), {"season": self.season}).mappings()]
        if not quotes:
            raise HTTPException(404, "Nessun listino Serie A importato per questa stagione.")
        self.identity_links = quotation_identity_links(self.engine)
        canonical = lambda pid: canonical_player_id(pid, self.identity_links)
        data = defaultdict(list)
        profiles = {}
        for record in records:
            if record["kind"] == "player_profile":
                if record["local_player_id"] is not None:
                    profiles[canonical(record["local_player_id"])] = record["payload"]
            else:
                data[record["kind"]].append(record)
        teams = {canonical_team_name(r["payload"]["team"]["name"]): r["external_team_id"] for r in data["team"]}
        self.reference = {}
        for q in quotes:
            pid = q["external_player_id"]  # Stable imported-list identity, even before a local association exists.
            local_id = canonical(q["player_id"])
            profile = profiles.get(local_id, {})
            from app.services.player_name_service import VERIFIED_DISPLAY_NAMES
            if str(profile.get("id")) in VERIFIED_DISPLAY_NAMES:
                profile = {"name": VERIFIED_DISPLAY_NAMES[str(profile["id"])]}
            tid = next((teams[k] for value in [q["team_slug"], q["local_team"], q["team_code"]]
                        if (k := canonical_team_name(value)) in teams), None)
            self.reference[pid] = {"reference_price": q["classic_current"], "reference_initial": q["classic_initial"],
                "reference_at": q["captured_at"], "local_player_id": local_id, "team_id": tid,
                "reference_name": q["player_name"], "team_name": q["local_team"] or q["team_slug"] or q["team_code"]}
            role = str(q["classic_role"] or "").upper()
            data["squad_player"].append({"external_player_id": pid, "external_team_id": tid,
                "payload": {"id": pid, "position": {"P":"Goalkeeper","D":"Defender","C":"Midfielder","A":"Attacker"}.get(role),
                            "name": full_name(profile) if profile else q["player_name"],
                            "identity_resolved": q["player_id"] is not None}})
            data["player_profile"].append({"external_player_id": pid,
                "payload": profile or {"name": q["player_name"]}})
        return data

    def ratings(self, data, detail=False, inputs=False):
        from app.services.vt90_service import Vt90Service
        records = Vt90Service(self.engine).records(self.season, 135, allow_stale=True)
        canonical = lambda pid: canonical_player_id(pid, self.identity_links)
        candidates = defaultdict(set)
        for pid, reference in self.reference.items():
            if reference["local_player_id"] is not None:
                candidates[canonical(reference["local_player_id"])].add(pid)
        local_to_list = {local: next(iter(pids)) for local, pids in candidates.items() if len(pids) == 1}
        fixtures = {r["local_match_id"]: r for r in data["fixture"] if r.get("local_match_id")}
        output = {}
        for record in records:
            pid = local_to_list.get(canonical(record["player_id"]))
            fixture = fixtures.get(record["match_id"])
            if pid is None or fixture is None:
                continue
            observed = record.get("inputs") or {}
            digest = hashlib.sha256(json.dumps([record["vt90"], record.get("fvt90"), observed,
                record.get("calculated_at"), record.get("is_stale")], sort_keys=True, default=str).encode()).hexdigest()
            key = pid, fixture["external_fixture_id"]
            previous = output.get(key)
            if previous is not None and previous["coverage"] >= (record.get("coverage") or 0):
                continue
            output[key] = {"player_id": pid, "team_id": record.get("api_team_id"),
                "fixture_id": fixture["external_fixture_id"], "vt90": record["vt90"],
                "fantasy_vote": record.get("fvt90"), "minutes": record.get("minutes"),
                "input_data": observed, "source_hash": digest, "is_stale": record.get("is_stale", False),
                "coverage": record.get("coverage") or 0}
        return list(output.values())

    def summary(self):
        data = self.data()
        return {"competition":"serie-a","name":"Serie A","season":self.season,"mode":"quotation_comparison",
            "teams_list":[{"id":r["external_team_id"],"name":r["payload"]["team"]["name"]} for r in data["team"]],
            "updated_at":max((r["reference_at"] for r in self.reference.values()),default=None),
            "reference_available":True, "reference_players":len(self.reference),
            "unresolved":sum(r["local_player_id"] is None for r in self.reference.values())}
