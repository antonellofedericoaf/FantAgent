from app.normalization.player_names import TRANSLITERATION
import json
import hashlib
import math
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from app.core.data_sources import API_FOOTBALL_SOURCE, LEGACY_ADVANCED_SOURCE
from app.normalization.team_names import canonical_team_name, same_team


class ProbableLineupConsensusService:
    CACHE_PATH = Path("data/runtime/probable_lineups_consensus.json")
    SNAPSHOT_DIR = Path("data/probable_lineup_snapshots")
    USER_AGENT = "Mozilla/5.0 (compatible; FantAgent/0.3; local analysis)"
    SOURCES = {
        "gazzetta": {
            "label": "Gazzetta",
            "url": "https://www.gazzetta.it/Calcio/prob_form/?refresh_ce",
            "weight": 1.0,
        },
        "fantacalcio": {
            "label": "Fantacalcio.it",
            "url": "https://www.fantacalcio.it/probabili-formazioni-serie-a",
            "weight": 1.0,
        },
        "sosfanta": {
            "label": "SOS Fanta",
            "url": "https://www.sosfanta.com/lista-formazioni/probabili-formazioni-serie-a/",
            "weight": 1.0,
        },
        "sky": {
            "label": "Sky Sport",
            "url": "https://sport.sky.it/calcio/serie-a/probabili-formazioni",
            "weight": 1.0,
        },
        "corriere": {
            "label": "Corriere dello Sport",
            "url": "https://www.corrieredellosport.it/probabili-formazioni/calcio/serie-a",
            "weight": 1.0,
        },
        "fantamaster": {
            "label": "FantaMaster",
            "url": "https://www.fantamaster.it/probabili-formazioni-serie-a-live/",
            "weight": 1.0,
        },
    }

    MODEL_VERSION = "probable_lineups_consensus_v4_source_choices"
    CACHE_MAX_AGE_SECONDS = 6 * 3600
    SOURCE_MAX_AGE_SECONDS = 48 * 3600
    FIXTURE_HORIZON_DAYS = 7

    def __init__(self, fixture_provider=None, official_provider=None, clock=None):
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._fixture_provider = fixture_provider or self._local_fixtures
        self._official_provider = official_provider or self._local_official

    @staticmethod
    def _timestamp(value):
        try:
            parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
        except (AttributeError, TypeError, ValueError):
            return None

    def get_cached(self):
        try:
            result = json.loads(self.CACHE_PATH.read_text(encoding="utf-8"))
            if not isinstance(result, dict):
                raise ValueError("Invalid cache")
        except (OSError, ValueError):
            return {"generated_at": None, "fixtures": [], "sources": [], "stale": True,
                    "status": "insufficient_data", "outdated_model": False, "cache_age_seconds": None,
                    "warning": "Formazioni non ancora disponibili: aggiornamento richiesto all'amministratore."}
        generated = self._timestamp(result.get("generated_at"))
        age = int((self._clock() - generated).total_seconds()) if generated else None
        outdated_model = result.get("model_version") != self.MODEL_VERSION
        stale = outdated_model or age is None or age < 0 or age > self.CACHE_MAX_AGE_SECONDS
        return {**result, "stale": stale, "outdated_model": outdated_model, "cache_age_seconds": age,
                "warning": ("Modello precedente: aggiornamento richiesto all'amministratore."
                            if outdated_model else
                            "Dati non aggiornati: consulta la data e le fonti prima di scegliere la formazione."
                            if stale else result.get("warning"))}

    def get(self, refresh=False):
        return self.refresh() if refresh else self.get_cached()

    def refresh(self):
        fetched = {}
        with ThreadPoolExecutor(max_workers=max(1, len(self.SOURCES))) as pool:
            futures = {pool.submit(self._fetch, key, source): key
                       for key, source in self.SOURCES.items()}
            for future in as_completed(futures):
                key = futures[future]
                try:
                    fetched[key] = {**self.SOURCES[key], **future.result(), "key": key}
                except Exception as error:
                    fetched[key] = {**self.SOURCES[key], "key": key, "status": "error",
                                    "error": str(error)[:240]}
        try:
            result = self.build_consensus(fetched)
        except Exception:
            previous = self.get_cached()
            if previous.get("fixtures"):
                return {**previous, "stale": True,
                        "warning": "Aggiornamento non riuscito: mostrate le ultime formazioni disponibili."}
            raise
        usable = any(team["starters"] for fixture in result["fixtures"] for team in fixture["teams"])
        if not usable and fetched and all(r.get('status') == 'error' for r in fetched.values()):
            previous = self.get_cached()
            if previous.get('fixtures'):
                return {**previous, 'stale': True, 'last_checked_at': self._clock().isoformat(),
                        'warning': 'Impossibile contattare le fonti: conservato l’ultimo aggiornamento disponibile.'}
        if not usable:
            result["refresh_status"] = "checked_no_current_lineups"
            result["warning"] = None
            result["message"] = "Fonti controllate: non sono disponibili formazioni aggiornate per le prossime gare."
        if self.CACHE_PATH.exists():
            # Keep the previous publication as archive, never pass it off as today's check.
            previous_bytes = self.CACHE_PATH.read_bytes()
            self.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
            archive = self.SNAPSHOT_DIR / ("probable-lineups-archive-" + hashlib.sha256(previous_bytes).hexdigest()[:16] + ".json")
            if not archive.exists():
                archive.write_bytes(previous_bytes)
        serialized = json.dumps(result, ensure_ascii=False, indent=2)
        self.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.CACHE_PATH.parent,
                                prefix="probable-lineups-", suffix=".tmp", delete=False) as temporary:
            temporary.write(serialized)
            temporary_path = Path(temporary.name)
        temporary_path.replace(self.CACHE_PATH)
        self.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = self._clock().strftime("%Y%m%dT%H%M%SZ")
        (self.SNAPSHOT_DIR / f"probable-lineups-{stamp}.json").write_text(serialized, encoding="utf-8")
        return result

    def _local_fixtures(self, now):
        """Read the local calendar only; never discover matches from a publisher."""
        from app.database.connection import SessionLocal
        from app.database.models import Match
        with SessionLocal() as db:
            rows = db.query(Match).filter(
                Match.competition_scope == "club", Match.is_friendly.is_(False),
                Match.home_score.is_(None), Match.away_score.is_(None),
                Match.status.in_(("scheduled", "not_started", "upcoming", "NS", "TBD")),
            ).order_by(Match.id).all()
            return [{"match_id": row.id, "home_team": row.home_team, "away_team": row.away_team,
                     "kickoff_at": row.kickoff_at, "competition": row.competition,
                     "status": row.status, "season": row.football_season, "source": row.external_source} for row in rows]

    @staticmethod
    def _official_allowed(record):
        source = record.get("source")
        return source == API_FOOTBALL_SOURCE or (
            source in {"manual", "manual_verified"} and record.get("verified") is True
        )

    def _local_official(self, fixtures, now):
        from app.database.connection import SessionLocal
        from app.database.models import MatchTeamLineup
        ids = [match_id for fixture in fixtures for match_id in fixture["match_ids"]]
        if not ids:
            return []
        with SessionLocal() as db:
            rows = db.query(MatchTeamLineup).filter(
                MatchTeamLineup.match_id.in_(ids), MatchTeamLineup.confirmed.is_(True),
                MatchTeamLineup.source.in_((API_FOOTBALL_SOURCE, "manual", "manual_verified")),
                MatchTeamLineup.collected_at <= now.replace(tzinfo=None),
            ).all()
            result = []
            for row in rows:
                raw = row.raw_data or {}
                record = {"source": row.source, "verified": raw.get("verified") is True}
                if not self._official_allowed(record) or raw.get("source") == "sofascore":
                    continue
                starters = []
                for item in raw.get("players", []):
                    if item.get("substitute") is False:
                        name = (item.get("player") or {}).get("name")
                        if name:
                            starters.append({"player": name})
                result.append({"match_id": row.match_id, "team": row.team_name,
                               "confirmed": True, "formation": row.formation, "starters": starters,
                               "source": row.source, "verified": record["verified"],
                               "collected_at": row.collected_at})
            return result

    def _calendar(self, rows, now):
        selected = {}
        # Provider fixtures supersede placeholder kickoff times from another source.
        authoritative = {(canonical_team_name(r.get('home_team')), canonical_team_name(r.get('away_team')))
                         for r in rows if r.get('source') == API_FOOTBALL_SOURCE}
        for row in rows:
            if row.get('source') == LEGACY_ADVANCED_SOURCE:
                continue
            pair = (canonical_team_name(row.get('home_team')), canonical_team_name(row.get('away_team')))
            if pair in authoritative and row.get('source') != API_FOOTBALL_SOURCE:
                continue
            kickoff = self._timestamp(row.get("kickoff_at"))
            if (self._normal(row.get("competition")) not in {"serie a", "italy serie a", "italia serie a"}
                    or not kickoff or not now <= kickoff <= now + timedelta(days=self.FIXTURE_HORIZON_DAYS)
                    or row.get("status", "scheduled") not in {"scheduled", "not_started", "upcoming", "NS", "TBD"}
                    or not row.get("home_team") or not row.get("away_team")):
                continue
            key = (canonical_team_name(row["home_team"]), canonical_team_name(row["away_team"]), kickoff)
            if key not in selected:
                selected[key] = {**row, "fixture": f'{row["home_team"]} - {row["away_team"]}',
                                 "kickoff_at": kickoff.isoformat(), "match_ids": [], "teams": []}
            if row.get("match_id") is not None:
                selected[key]["match_ids"].append(row["match_id"])
        return sorted(selected.values(), key=lambda row: (row["kickoff_at"], row["fixture"]))

    def _eligibility(self, source, now):
        if source.get("status") != "ok":
            return source.get("status", "error"), 0, None
        fetched = self._timestamp(source.get("fetched_at"))
        published = self._timestamp(source.get("published_at"))
        # A newly fetched old article remains old; future metadata is not observable evidence.
        if (not fetched or fetched > now or (source.get("published_at") and not published)
                or (published and (published > now or published > fetched))):
            return "invalid_timestamp", 0, None
        age = (now - (published or fetched)).total_seconds()
        if age > self.SOURCE_MAX_AGE_SECONDS:
            return "stale", 0, age
        # These are freshness weights, not claims about a publisher's measured accuracy.
        return "ok", (0.5 if published is None else 1.0) * 2 ** (-age / (12 * 3600)), age

    def build_consensus(self, fetched, fixtures=None, as_of=None, official=None):
        """Deterministic reducer. Providers and source fixture records are injectable for offline tests."""
        now = self._timestamp(as_of) if as_of is not None else self._clock()
        calendar = self._calendar(self._fixture_provider(now) if fixtures is None else fixtures, now)
        official = self._official_provider(calendar, now) if official is None else official
        sources, evidence = [], []
        fingerprints = {}
        for key in sorted(fetched, key=lambda key: (-self._eligibility(fetched[key], now)[1], key)):
            source = {**fetched[key], "key": key}
            status, weight, age = self._eligibility(source, now)
            body = self._normal(source.get("raw_text") or source.get("text") or
                                BeautifulSoup(source.get("html", ""), "html.parser").get_text(" ", strip=True))
            canonical = source.get("canonical_url") or source.get("url", "")
            fingerprint = hashlib.sha256(body.encode()).hexdigest() if body else None
            duplicate = fingerprints.get(("body", fingerprint)) if fingerprint else None
            duplicate = duplicate or (fingerprints.get(("url", canonical)) if canonical else None)
            if status == "ok":
                if duplicate:
                    status = "duplicate"
                else:
                    if fingerprint:
                        fingerprints[("body", fingerprint)] = key
                    if canonical:
                        fingerprints[("url", canonical)] = key
                    evidence.append((source, weight, self._source_fixtures(source, calendar)))
            sources.append({"key": key, "label": source.get("label", key), "url": source.get("url"),
                            "weight": round(weight, 4) if status == "ok" else 0,
                            "accuracy_weight": None, "status": status, "duplicate_of": duplicate,
                            "error": source.get("error"), "matchday": source.get("matchday") or self._matchday(source.get("text", "")),
                            "fetched_at": source.get("fetched_at"), "published_at": source.get("published_at"),
                            "age_seconds": age, "timestamp_basis": "published" if source.get("published_at") else "fetched"})
        for fixture in calendar:
            for team_name in (fixture["home_team"], fixture["away_team"]):
                rows = []
                for source, weight, source_fixtures in evidence:
                    for source_fixture in source_fixtures:
                        if not self._same_fixture(source_fixture, fixture):
                            continue
                        scoped_weight = weight
                        if source_fixture.get('published_at'):
                            scoped_status, scoped_weight, _ = self._eligibility({**source, 'published_at': source_fixture['published_at']}, now)
                            if scoped_status != 'ok':
                                continue
                        for team in source_fixture.get("teams", []):
                            if same_team(team.get("team"), team_name):
                                rows.append((source["key"], scoped_weight, team))
                confirmed = [row for row in official
                             if self._official_allowed(row)
                             and row.get("confirmed") is True and row.get("match_id") in fixture["match_ids"]
                             and same_team(row.get("team"), team_name)
                             and self._timestamp(row.get("collected_at")) is not None
                             and self._timestamp(row["collected_at"]) <= now
                             and len(row.get("starters", [])) == 11
                             and len({self._normal(p.get("player")) for p in row.get("starters", [])
                                      if p.get("player")}) == 11]
                usable_rows = [row for row in rows if len(row[2].get("starters", [])) == 11
                               and len({self._normal(p.get("player")) for p in row[2]["starters"] if p.get("player")}) == 11]
                team = self._consensus_team(team_name, usable_rows, len(sources))
                team["source_availability"] = {}
                for meta in sources:
                    available = any(row[0] == meta["key"] for row in usable_rows)
                    partial = any(row[0] == meta["key"] for row in rows)
                    reason = ("Formazione incompleta" if partial else
                              "Pagina non aggiornata" if meta["status"] == "stale" else
                              "Fonte non raggiungibile" if meta["status"] == "error" else
                              "Fonte duplicata; esclusa dal consenso" if meta["status"] == "duplicate" else
                              "Nessuna formazione aggiornata per questa squadra e partita")
                    team["source_availability"][meta["key"]] = {
                        "status":"available" if available else "unavailable",
                        "reason":None if available else reason}
                if confirmed:
                    chosen = max(confirmed, key=lambda row: (
                        row.get("source") == API_FOOTBALL_SOURCE, self._timestamp(row["collected_at"]),
                        row.get("source", ""),
                    ))
                    team.update({"formation": chosen.get("formation"), "status": "official", "confirmed": True,
                                 "confidence": "official",
                                 "official_source": chosen.get("source"),
                                 "official_collected_at": self._timestamp(chosen["collected_at"]).isoformat(),
                                 "starters": [{**p, "probability": 100, "source_probability": None,
                                               "probability_kind": "confirmed", "confidence": "official", "confirmations": 1,
                                               "sources_confirming": [chosen.get("source")],
                                               "sources_available": 1, "source_details": {},
                                               "disagreement": False} for p in chosen["starters"]],
                                 "notes": "Formazione ufficiale confermata per questa partita."})
                from app.services.probable_source_choices import annotate_source_choices
                annotate_source_choices(team, usable_rows)
                fixture["teams"].append(team)
            fixture['source_availability'] = {}
            for meta in sources:
                matched = any(source['key'] == meta['key'] and any(
                    self._same_fixture(scoped, fixture) and any(t.get('starters') for t in scoped.get('teams', []))
                    and (not scoped.get('published_at') or self._eligibility({**source, 'published_at': scoped['published_at']}, now)[0] == 'ok')
                    for scoped in scoped_rows) for source, _, scoped_rows in evidence)
                fixture['source_availability'][meta['key']] = {'status': 'available' if matched else 'pending',
                                                              'label': meta['label'], 'url': meta['url'] if matched else None}
            fixture["status"] = ("insufficient_data" if not any(t["starters"] for t in fixture["teams"])
                                 else "ok" if all(len(t["starters"]) == 11 for t in fixture["teams"]) else "partial")
        complete = bool(calendar) and all(f["status"] == "ok" for f in calendar)
        usable = any(t["starters"] for f in calendar for t in f["teams"])
        return {"model_version": self.MODEL_VERSION, "outdated_model": False,
                "generated_at": now.isoformat(), "fixtures": calendar, "sources": sources,
                "status": "ok" if complete else "partial" if usable else "insufficient_data",
                "stale": False, "cache_age_seconds": 0,
                "warning": None if complete else "Dati insufficienti: copertura delle formazioni incompleta.",
                "disclaimer": "Consenso editoriale euristico, non probabilita calibrata. Percentuali pubblicate separate dai valori interni; pesi di freschezza, accuratezza non validata."}

    def _same_fixture(self, source, target):
        if not (same_team(source.get("home_team"), target["home_team"])
                and same_team(source.get("away_team"), target["away_team"])):
            return False
        if source.get("match_id") is not None and source["match_id"] not in target["match_ids"]:
            return False
        if source.get("kickoff_at") and self._timestamp(source["kickoff_at"]) != self._timestamp(target["kickoff_at"]):
            return False
        return True  # Pair scoped to the short, fresh local calendar window.

    def _consensus_team(self, name, rows, total_sources):
        from app.services.probable_player_names import player_aliases
        aliases = player_aliases(rows)
        players, counted, section_fingerprints = {}, [], set()
        selections = []
        duplicates = {}
        formation = None
        ballots = []
        for key, weight, team in sorted(rows, key=lambda row: (-row[1], row[0])):
            # Also collapse identical scoped articles when publisher navigation differs.
            content = self._normal(team.get("evidence_text"))
            fingerprint = hashlib.sha256(content.encode()).hexdigest() if content else None
            if key in counted or (fingerprint and fingerprint in section_fingerprints):
                if key not in counted:
                    duplicates[key] = "identical_team_article"
                continue
            counted.append(key)
            if fingerprint:
                section_fingerprints.add(fingerprint)
            nominations = [aliases.get(self._normal(p.get("player")),self._normal(p.get("player"))) for p in team.get("starters", [])]
            selections.append((key, weight, team, list(dict.fromkeys(nominations))))
            for item in team.get("starters", []) + team.get("signals", []):
                player_name = item.get("player", "").strip()
                normalized = aliases.get(self._normal(player_name),self._normal(player_name))
                if not normalized:
                    continue
                published = item.get("published_probability", item.get("probability"))
                if published is not None:
                    if isinstance(published, bool) or not isinstance(published, (int, float)) or not math.isfinite(published) or not 0 <= published <= 100:
                        continue
                    signal = {"status": "published", "value": published, "estimated": False,
                              "published_probability": published, "heuristic_value": None}
                else:
                    status = item.get("status", "starter")
                    value = {"starter": 90, "ballot": 50, "bench": 15, "unavailable": 0}.get(status)
                    if value is None:
                        continue
                    signal = {"status": status, "value": value, "estimated": True,
                              "published_probability": None, "heuristic_value": value}
                row = players.setdefault(normalized, {"player": player_name, "details": {}})
                row["details"][key] = {**signal, "weight": weight, "selection_status":item.get("status","starter")}
        candidates = []
        for row in players.values():
            details = row["details"]
            values = list(details.values())
            confirming = [key for key, signal in details.items()
                          if signal.get("selection_status") == "starter" or signal["status"] == "ballot"
                          or (signal["status"] == "published" and signal["value"] > 0
                              and signal.get("selection_status") not in {"bench","unavailable"})]
            if not confirming:
                continue
            score = sum(s["value"] * s["weight"] for s in values) / sum(s["weight"] for s in values)
            published = [s["published_probability"] for s in values if not s["estimated"]]
            spread = max(s["value"] for s in values) - min(s["value"] for s in values)
            candidates.append({"player": row["player"], "probability": round(score, 1),
                               "source_probability": published[0] if len(published) == 1 else None,
                               "published_probabilities": {k: s["published_probability"] for k, s in details.items()
                                                           if not s["estimated"]},
                               "probability_kind": "editorial_heuristic", "sources_confirming": confirming,
                               "source_details": details, "confirmations": len(confirming),
                               "sources_available": len(counted), "disagreement": spread >= 25,
                               "confidence": "disputed" if spread >= 25 else "corroborated" if len(values) >= 2 else "single_source",
                               "signal_range": spread, "coverage": len(details)})
        candidates.sort(key=lambda row: (-row["probability"], -row["confirmations"], self._normal(row["player"])))
        # Keep an observed XI's order for the JS formation renderer. Do not assemble
        # an invented XI from fragments or rank a goalkeeper into an attacking slot.
        by_name = {aliases.get(self._normal(p["player"]),self._normal(p["player"])): p for p in candidates}
        selected = []
        reference = None
        for key, weight, team, names in selections:
            eligible_names = [n for n in names if n in by_name and key in by_name[n]["sources_confirming"]]
            if not eligible_names or len(eligible_names) > 11:
                continue
            quality = (len(eligible_names) == 11, weight, len(eligible_names))
            if reference is None or quality > reference:
                reference = quality
                selected = eligible_names
                formation = team.get("formation")
                ballots = team.get("ballots", [])
        starters = [by_name[n] for n in selected]
        selection_sets = {frozenset(names) for _, _, _, names in selections if names}
        roster_disagreement = len(selection_sets) > 1
        return {"team": name, "formation": formation, "starters": starters, "ballots": ballots,
                "confirmed": False, "status": "probable" if len(starters) == 11 else "insufficient_data",
                "confidence": ("insufficient_data" if len(starters) < 11 else "disputed"
                               if roster_disagreement or any(p["disagreement"] for p in candidates)
                               else "corroborated" if len(counted) >= 2 else "single_source"),
                "duplicate_sources": duplicates,
                "coverage": {"eligible_sources": len(counted), "configured_sources": total_sources,
                             "players": len(candidates), "selected_starters": len(starters)},
                "disagreement": roster_disagreement or any(p["disagreement"] for p in candidates),
                "roster_disagreement": roster_disagreement,
                "alternatives": [p for p in candidates if aliases.get(self._normal(p["player"]),self._normal(p["player"])) not in selected],
                "notes": (f"Fonti indipendenti utilizzabili: {len(counted)}. "
                          + ("Dati insufficienti per un undici completo." if len(starters) < 11
                             else "Consenso editoriale; verificare eventuali disaccordi."))}

    def _source_fixtures(self, source, calendar):
        if "fixtures" in source:
            return source["fixtures"]
        from app.services.probable_editorial_parsers import parse_gazzetta, parse_fantacalcio, parse_sky, parse_corriere, parse_fantamaster
        parsers = {'sky':parse_sky,'corriere':parse_corriere,'fantamaster':parse_fantamaster}
        if source.get('key') in parsers:
            return parsers[source['key']](source.get('html',''))
        if source.get('key') == 'gazzetta' and 'bck-box-match-details' in source.get('html', ''):
            return parse_gazzetta(source['html'])
        if source.get('key') == 'fantacalcio' and 'match-item' in source.get('html', ''):
            return parse_fantacalcio(source['html'])
        if source.get("key") == "sosfanta":
            return self._parse_sosfanta(source.get("html", ""))
        # Parse only explicit fixture/team sections and player entries, never page-wide mentions.
        soup = BeautifulSoup(source.get("html", ""), "html.parser")
        result = []
        for fixture in calendar:
            headings = []
            for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
                text = self._normal(heading.get_text(" ", strip=True))
                home, away = self._normal(fixture["home_team"]), self._normal(fixture["away_team"])
                if text == f"{home} {away}":
                    headings.append(heading)
            for heading in headings:
                current_team = None
                current_status = "starter"
                teams = {}
                for node in heading.next_elements:
                    if getattr(node, "name", None) in {"h1", "h2", "h3", "h4"}:
                        label = node.get_text(" ", strip=True)
                        if any(same_team(label, name) for name in (fixture["home_team"], fixture["away_team"])):
                            current_team = next(name for name in (fixture["home_team"], fixture["away_team"])
                                                if same_team(label, name))
                            current_status = "starter"
                            teams.setdefault(current_team, {"team": current_team, "starters": [], "signals": [],
                                                            "ballots": [], "evidence_text": ""})
                        elif self._normal(label) in {"titolari", "probabile formazione", "probabili formazioni"}:
                            current_status = "starter"
                        elif self._normal(label) in {"panchina", "riserve", "indisponibili", "infortunati", "squalificati", "ballottaggi"}:
                            current_status = {"panchina": "bench", "riserve": "bench",
                                              "ballottaggi": "ballot"}.get(self._normal(label), "unavailable")
                        elif current_team and re.fullmatch(r"[1-5](?:-[1-5]){2,4}", label.strip()):
                            teams[current_team]["formation"] = label.strip()
                        else:
                            break
                    if current_team and getattr(node, "name", None) in {"li", "td", "span", "p"}:
                        # Nested containers must not duplicate entries or turn prose into starters.
                        if node.find(["li", "td", "span", "p"]):
                            continue
                        text = " ".join(node.get_text(" ", strip=True).split())
                        match = re.fullmatch(r"(\d{1,3})%\s+(.+)|(.+?)\s+(\d{1,3})%", text)
                        if match:
                            name = match.group(2) or match.group(3)
                            value = int(match.group(1) or match.group(4))
                            target = "starters" if current_status == "starter" else "signals"
                            teams[current_team][target].append({"player": name, "published_probability": value})
                        elif ("lineup-team__name" in node.get("class", [])
                              or "player-name" in node.get("class", [])):
                            target = "starters" if current_status == "starter" else "signals"
                            teams[current_team][target].append({"player": text, "status": current_status})
                        teams[current_team]["evidence_text"] += " " + text
                if teams:
                    result.append({"home_team": fixture["home_team"], "away_team": fixture["away_team"],
                                   "teams": list(teams.values())})
        return result

    def _fetch(self, key, source):
        if key == "fantamaster":
            from app.services.fantamaster_lineup_parser import parse_fantamaster_live, updated_at
            response = requests.get("https://publicapi.fantamaster.it/lineups/",
                                    headers={"User-Agent":self.USER_AGENT},timeout=35)
            response.raise_for_status()
            data = response.json()
            fixtures = parse_fantamaster_live(data)
            return {**source,"key":key,"status":"ok","fixtures":fixtures,
                    "published_at":updated_at(data).isoformat(),"fetched_at":self._clock().isoformat(),
                    "canonical_url":source["url"],"matchday":data.get("day"),
                    "raw_text":json.dumps(fixtures,ensure_ascii=False)}
        response = requests.get(
            source["url"],
            headers={"User-Agent": self.USER_AGENT},
            timeout=35,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        extra_text = []
        if key == "corriere":
            from app.services.probable_editorial_parsers import parse_corriere
            if not parse_corriere(response.text):
                match = re.search(r'uID\\?":\\?"(\d+)',response.text)
                if match:
                    response = requests.get(source["url"] + "?match=" + match[1],
                                            headers={"User-Agent":self.USER_AGENT},timeout=35)
                    response.raise_for_status()
                    soup = BeautifulSoup(response.text,"html.parser")
        from app.services.probable_editorial_parsers import publication_timestamp
        published_at = publication_timestamp(soup, key)
        canonical_node = soup.select_one('link[rel="canonical"]')
        raw_text = " ".join([soup.get_text(" ", strip=True), *extra_text])
        text_value = self._normal(" ".join(
            [soup.get_text(" ", strip=True), *extra_text]
        ))
        return {
            "key": key,
            **source,
            "status": "ok",
            "fetched_at": self._clock().isoformat(),
            "published_at": published_at,
            "canonical_url": canonical_node.get("href") if canonical_node else source["url"],
            "html": response.text,
            "text": text_value,
            "raw_text": raw_text,
        }

    def _parse_sosfanta(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        fixtures = []
        for heading in soup.find_all("h3"):
            if self._normal(heading.get_text(" ", strip=True)) != "titolari":
                continue
            previous_teams = []
            for team_heading in heading.find_all_previous("h2"):
                name = " ".join(team_heading.get_text(" ", strip=True).split())
                if name and name.lower() not in {
                    "le squadre di serie a",
                    "probabili formazioni serie a",
                }:
                    previous_teams.append(name)
                if len(previous_teams) == 2:
                    break
            if len(previous_teams) != 2:
                continue
            away, home = previous_teams[0], previous_teams[1]
            previous_formations = []
            for value in heading.find_all_previous(string=True):
                candidate = " ".join(str(value).split())
                if re.match(r"^[1-5](?:-[1-5]){2,4}$", candidate):
                    previous_formations.append(candidate)
                if len(previous_formations) == 2:
                    break
            away_formation = (
                previous_formations[0] if previous_formations else None
            )
            home_formation = (
                previous_formations[1] if len(previous_formations) > 1 else None
            )
            players = []
            node = heading.find_next()
            while node and not (
                getattr(node, "name", None) == "h3"
            ):
                if getattr(node, "name", None) == "li":
                    value = " ".join(node.get_text(" ", strip=True).split())
                    match = re.match(r"^(\d{1,3})%\s+(.+)$", value)
                    if match:
                        players.append({
                            "player": match.group(2).strip(),
                            "probability": int(match.group(1)),
                        })
                node = node.find_next()
            if len(players) < 22:
                continue
            team_rows = [
                {
                    "team": home, "formation": home_formation,
                    "starters": players[:11], "ballots": [],
                },
                {
                    "team": away, "formation": away_formation,
                    "starters": players[11:22], "ballots": [],
                },
            ]
            ballot_heading = node
            if ballot_heading and self._normal(
                ballot_heading.get_text(" ", strip=True)
            ) == "ballottaggi":
                ballot_node = ballot_heading.find_next()
                while ballot_node and not (
                    getattr(ballot_node, "name", None) == "h3"
                ):
                    if getattr(ballot_node, "name", None) == "li":
                        value = " ".join(
                            ballot_node.get_text(" ", strip=True).split()
                        )
                        match = re.match(
                            r"^(\d{1,3})%\s*-\s*(\d{1,3})%\s+(.+?)\s+-\s+(.+)$",
                            value,
                        )
                        if match:
                            ballot = {
                                "first_probability": int(match.group(1)),
                                "second_probability": int(match.group(2)),
                                "first": match.group(3).strip(),
                                "second": match.group(4).strip(),
                            }
                            target = self._ballot_team(ballot, team_rows)
                            target["ballots"].append(ballot)
                    ballot_node = ballot_node.find_next()
            article = heading.find_parent('article')
            kickoff_node = article.select_one('time[datetime]') if article else None
            fixtures.append({
                **({'kickoff_at': kickoff_node['datetime']} if kickoff_node else {}),
                "fixture": f"{home} - {away}",
                "home_team": home,
                "away_team": away,
                "teams": team_rows,
            })
        return fixtures

    def _ballot_team(self, ballot, teams):
        names = {
            self._normal(player["player"])
            for player in teams[0]["starters"]
        }
        return (
            teams[0]
            if self._normal(ballot["first"]) in names
            else teams[1]
        )

    @staticmethod
    def _matchday(value):
        match = re.search(
            r"(?:giornata\s+(\d{1,2})|(\d{1,2})\s*(?:a|o)?\s*giornata)",
            value or "",
        )
        if not match:
            return None
        return int(match.group(1) or match.group(2))

    @staticmethod
    def _team_notes(team):
        ballots = team.get("ballots", [])
        if not ballots:
            return "Undici senza ballottaggi espliciti nella fonte percentuale."
        close = sum(
            abs(item["first_probability"] - item["second_probability"]) <= 10
            for item in ballots
        )
        return (
            f"{len(ballots)} ballottaggi segnalati"
            + (f", di cui {close} molto aperti." if close else ".")
        )

    @staticmethod
    def _normal(value):
        plain = unicodedata.normalize("NFKD", (value or "").translate(TRANSLITERATION).casefold())
        return " ".join(
            re.sub(
                r"[^a-z0-9]+",
                " ",
                "".join(
                    char for char in plain
                    if not unicodedata.combining(char)
                ),
            ).split()
        )
