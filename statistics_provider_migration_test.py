"""No production deletions: backup integrity and guarded migration tests."""
import gzip
import hashlib
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from app.services.statistics_provider_migration import StatisticsProviderMigration as M


def backup_fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(M,"ROOT",tmp_path)
    rows={table:[] for table in M.TABLES}
    rows["appearances"]=[{"id":1,"source":"sofascore","minutes":90}]
    path=tmp_path/"legacy.jsonl.gz"
    counts={table:len(items) for table,items in rows.items()}
    with gzip.open(path,"wt",encoding="utf-8") as stream:
        stream.write(json.dumps({"format":1,"source":"sofascore","counts":counts})+"\n")
        for table,items in rows.items():
            for row in items:stream.write(json.dumps({"table":table,"row":row})+"\n")
    manifest={"file":path.name,"counts":counts,
              "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
              "table_hashes":{table:hashlib.sha256(b"".join(M._canonical(row) for row in items)).hexdigest()
                              for table,items in rows.items()}}
    target=tmp_path/"manifest.json";target.write_text(json.dumps(manifest))
    return target,path,manifest


def test_backup_verified_before_migration(tmp_path,monkeypatch):
    target,path,manifest=backup_fixture(tmp_path,monkeypatch)
    assert M.verify(target)==(manifest,path)


def test_corrupt_backup_is_rejected(tmp_path,monkeypatch):
    target,path,_=backup_fixture(tmp_path,monkeypatch)
    with path.open("ab") as stream:stream.write(b"changed")
    with pytest.raises(ValueError,match="Checksum"):M.verify(target)


def test_manifest_cannot_escape_backup_directory(tmp_path,monkeypatch):
    target,path,manifest=backup_fixture(tmp_path,monkeypatch)
    manifest["file"]="../outside.jsonl.gz";target.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="Percorso"):M.verify(target)


def test_count_or_content_tampering_is_rejected(tmp_path,monkeypatch):
    target,path,manifest=backup_fixture(tmp_path,monkeypatch)
    manifest["table_hashes"]["appearances"]="0"*64;target.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="Contenuto"):M.verify(target)


def test_no_delete_when_replacement_coverage_missing(tmp_path,monkeypatch):
    target,_,_=backup_fixture(tmp_path,monkeypatch)
    engine=MagicMock();connection=engine.begin.return_value.__enter__.return_value
    with patch("app.services.statistics_provider_migration.engine",engine),patch.object(M,"coverage",return_value={"ready":False}):
        with pytest.raises(ValueError,match="Sostituzione bloccata"):M.purge(target,"2026-2027")
    statements=[str(call.args[0]) for call in connection.execute.call_args_list]
    assert not any(sql.startswith("DELETE") for sql in statements)
    assert engine.begin.return_value.__exit__.call_args.args[0] is ValueError


@pytest.mark.parametrize("kickoff", ["2026-08-22T18:45:00Z", "2026-08-22T20:45:00+02:00"])
def test_fixture_key_accepts_persisted_iso_dates(kickoff):
    row = {"kickoff_at": kickoff, "home_team": "Inter", "away_team": "Milan"}
    assert M._fixture_key(row)[0] == "2026-08-22"


def test_coverage_invalid_dates_never_authorize_purge():
    row = {"id": 1, "kickoff_at": "invalid", "home_team": "Inter", "away_team": "Milan"}
    connection = MagicMock()
    connection.execute.return_value.mappings.return_value.all.side_effect = [[row], [row]]
    result = M.coverage(connection, "2026-2027")
    assert not result["ready"]
    assert result["missing_match_ids"] == [1]


def test_coverage_matches_text_timestamp_to_datetime():
    from datetime import datetime, timezone
    legacy = {"id": 1, "kickoff_at": "2026-08-22T20:45:00+02:00", "home_team": "Inter", "away_team": "Milan"}
    replacement = {**legacy, "id": 2, "kickoff_at": datetime(2026, 8, 22, 18, 45, tzinfo=timezone.utc)}
    connection = MagicMock()
    connection.execute.return_value.mappings.return_value.all.side_effect = [[legacy], [replacement]]
    result = M.coverage(connection, "2026-2027")
    assert result["ready"]
    assert result["missing_match_ids"] == []
