"""Recoverable, explicitly invoked retirement of SofaScore statistics."""
import gzip
import hashlib
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text
from app.database.connection import engine
from app.normalization.team_names import canonical_team_name


class StatisticsProviderMigration:
    ROOT = Path(__file__).resolve().parents[2] / "data" / "provider_backups"
    # Fixed SQL identifiers/predicates, never supplied by callers.
    TABLES = {
        "appearances": "source = 'sofascore'",
        "player_stats": "appearance_id IN (SELECT id FROM appearances WHERE source = 'sofascore')",
        "appearance_advanced_stats": "source = 'sofascore'",
        "match_team_lineups": "source = 'sofascore'",
        "match_external_identities": "source = 'sofascore'",
        "player_external_identities": "source = 'sofascore'",
        "player_external_season_stats": "source = 'sofascore'",
    }

    @classmethod
    def inventory(cls, connection):
        return {table: connection.execute(text(f"SELECT COUNT(*) FROM {table} WHERE {where}")).scalar_one()
                for table, where in cls.TABLES.items()}

    @classmethod
    def backup(cls):
        cls.ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = cls.ROOT / f"sofascore-{stamp}-{uuid4().hex[:8]}.jsonl.gz"
        counts = Counter()
        hashes = {table: hashlib.sha256() for table in cls.TABLES}
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                expected = cls.inventory(connection)
                descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as raw, gzip.open(raw, "wt", encoding="utf-8") as output:
                    output.write(json.dumps({"format": 1, "source": "sofascore", "counts": expected}) + "\n")
                    for table, where in cls.TABLES.items():
                        result = connection.execution_options(stream_results=True).execute(text(
                            f"SELECT to_jsonb(t) FROM {table} t WHERE {where} ORDER BY id"))
                        for row in result:
                            output.write(json.dumps({"table": table, "row": row[0]}, ensure_ascii=False) + "\n")
                            hashes[table].update(cls._canonical(row[0]))
                            counts[table] += 1
        actual = {table: counts[table] for table in cls.TABLES}
        if actual != expected:
            raise RuntimeError("Backup incompleto; nessun dato è stato eliminato.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest = {"format": 1, "file": path.name, "sha256": digest, "counts": expected,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "table_hashes": {table: value.hexdigest() for table, value in hashes.items()}}
        manifest_path = path.with_suffix(path.suffix + ".manifest.json")
        descriptor = os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(manifest, output, ensure_ascii=False, indent=2)
        cls.verify(manifest_path)
        return {**manifest, "manifest": str(manifest_path), "backup": str(path)}

    @classmethod
    def verify(cls, manifest_path):
        manifest_path = Path(manifest_path).resolve()
        if not manifest_path.is_relative_to(cls.ROOT.resolve()):
            raise ValueError("Il manifest deve essere nella cartella backup del progetto.")
        manifest = json.loads(manifest_path.read_text())
        path = (manifest_path.parent / manifest["file"]).resolve()
        if path.parent != manifest_path.parent:
            raise ValueError("Percorso backup non valido.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != manifest["sha256"]:
            raise ValueError("Checksum backup non valido.")
        counts = Counter()
        hashes = {table: hashlib.sha256() for table in cls.TABLES}
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            header = json.loads(next(stream))
            if header.get("source") != "sofascore" or header.get("format") != 1:
                raise ValueError("Formato backup non valido.")
            for line in stream:
                record = json.loads(line)
                if record["table"] not in cls.TABLES or not isinstance(record["row"], dict):
                    raise ValueError("Record backup non valido.")
                counts[record["table"]] += 1
                hashes[record["table"]].update(cls._canonical(record["row"]))
        if {table: counts[table] for table in cls.TABLES} != manifest["counts"]:
            raise ValueError("Conteggi backup non validi.")
        if {table: value.hexdigest() for table, value in hashes.items()} != manifest["table_hashes"]:
            raise ValueError("Contenuto backup non valido.")
        return manifest, path

    @staticmethod
    def _canonical(row):
        return (json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)+"\n").encode("utf-8")

    @staticmethod
    def _fixture_key(row):
        kickoff = row["kickoff_at"]
        # The persisted column is text; offline callers may already supply datetime.
        if isinstance(kickoff, str):
            try:
                kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
            except ValueError:
                kickoff = None
        if isinstance(kickoff, datetime) and kickoff.tzinfo is not None:
            kickoff = kickoff.astimezone(timezone.utc)
        return (kickoff.date().isoformat() if isinstance(kickoff, datetime) else None,
                canonical_team_name(row["home_team"]), canonical_team_name(row["away_team"]))

    @classmethod
    def coverage(cls, connection, season):
        legacy = connection.execute(text("""
            SELECT DISTINCT m.id, m.home_team, m.away_team, m.kickoff_at
            FROM matches m JOIN appearances a ON a.match_id=m.id
            WHERE a.source='sofascore' AND m.football_season=:season
              AND lower(m.competition) LIKE 'serie a%'
              AND m.status IN ('completed','finished')
        """), {"season": season}).mappings().all()
        replacement = connection.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.kickoff_at
            FROM matches m JOIN appearances a ON a.match_id=m.id
            JOIN appearance_advanced_stats s ON s.appearance_id=a.id
            WHERE a.source='api_football' AND s.source='api_football'
              AND m.football_season=:season AND lower(m.competition) LIKE 'serie a%'
              AND m.status IN ('completed','finished') AND s.raw_stats::jsonb <> '{}'::jsonb
              AND (SELECT COUNT(DISTINCT lower(l.team_name)) FROM match_team_lineups l
                   WHERE l.match_id=m.id AND l.source='api_football' AND l.confirmed IS TRUE)>=2
            GROUP BY m.id, m.home_team, m.away_team, m.kickoff_at
            HAVING COUNT(DISTINCT a.player_id)>=22
        """), {"season": season}).mappings().all()
        covered = {key for row in replacement if (key := cls._fixture_key(row))[0] is not None}
        missing = [row["id"] for row in legacy if not row["kickoff_at"] or cls._fixture_key(row) not in covered]
        return {"season": season, "legacy_matches": len(legacy),
                "complete_api_matches": len(replacement), "missing_match_ids": missing,
                "ready": bool(covered) and not missing}

    @classmethod
    def purge(cls, manifest_path, season):
        manifest, path = cls.verify(manifest_path)
        with engine.begin() as connection:
            # Freeze the exact source rows while checking the backup and deleting.
            connection.execute(text("SET LOCAL lock_timeout='5s'"))
            for table in cls.TABLES:
                connection.execute(text(f"LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE"))
            coverage = cls.coverage(connection, season)
            if not coverage["ready"]:
                raise ValueError("Sostituzione bloccata: mancano statistiche API-Football complete per le partite richieste.")
            if cls.inventory(connection) != manifest["counts"]:
                raise ValueError("Lo storico è cambiato dopo il backup: crea un nuovo backup.")
            for table, where in cls.TABLES.items():
                digest = hashlib.sha256()
                rows = connection.execution_options(stream_results=True).execute(text(
                    f"SELECT to_jsonb(t) FROM {table} t WHERE {where} ORDER BY id"))
                for row in rows:
                    digest.update(cls._canonical(row[0]))
                if digest.hexdigest() != manifest["table_hashes"][table]:
                    raise ValueError("Lo storico è cambiato dopo il backup: nessun dato eliminato.")
            connection.execution_options(stream_results=False)
            conflicts = connection.execute(text("""
                SELECT COUNT(*) FROM appearance_advanced_stats s JOIN appearances a ON a.id=s.appearance_id
                WHERE a.source='sofascore' AND s.source<>'sofascore'
            """)).scalar_one()
            if conflicts:
                raise ValueError("Riferimenti di altre fonti: migrazione da verificare prima della rimozione.")
            removed = {}
            for table in ("player_stats", "appearance_advanced_stats", "appearances", "match_team_lineups",
                          "match_external_identities", "player_external_identities", "player_external_season_stats"):
                removed[table] = connection.execute(text(
                    f"DELETE FROM {table} WHERE {cls.TABLES[table]}" )).rowcount
            connection.execute(text("DELETE FROM derived_result_cache"))
            if any(cls.inventory(connection).values()):
                raise RuntimeError("Verifica finale fallita: transazione annullata.")
        return {"removed": removed, "backup_manifest": str(manifest_path), "coverage": coverage}

    @classmethod
    def restore(cls, manifest_path):
        manifest, path = cls.verify(manifest_path)
        # Parents first, then their dependent statistics. Shared matches/players remain intact.
        with gzip.open(path, "rt", encoding="utf-8") as stream, engine.begin() as connection:
            next(stream)
            restored = Counter()
            for line in stream:
                record = json.loads(line)
                table = record["table"]
                current = connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t WHERE id=:id"),
                                             {"id": record["row"]["id"]}).scalar()
                if current is not None and current != record["row"]:
                    raise ValueError("Conflitto nel ripristino: nessun dato sovrascritto.")
                if current is None:
                    connection.execute(text(f"INSERT INTO {table} SELECT (json_populate_record(NULL::{table}, CAST(:row AS json))).*"),
                                       {"row": json.dumps(record["row"])})
                    restored[table] += 1
            connection.execute(text("DELETE FROM derived_result_cache"))
        return dict(restored)
