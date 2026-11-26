"""Offline reliability regressions for the calendar-based editorial consensus."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService


NOW = datetime(2026, 11, 16, 12, tzinfo=timezone.utc)


def calendar(match_id=10, **changes):
    return {**{"match_id": match_id, "home_team": "Inter", "away_team": "Milan",
               "competition": "Serie A", "status": "scheduled",
               "kickoff_at": (NOW + timedelta(days=1)).isoformat()}, **changes}


def team(name="Inter", count=11, **changes):
    return {**{"team": name, "formation": "3-5-2", "ballots": [],
               "starters": [{"player": f"{name} Player {i}", "probability": 80} for i in range(count)]},
            **changes}


def source(key="sky", teams=None, **changes):
    return {**{"key": key, "label": key, "url": f"https://{key}.test/article",
               "status": "ok", "fetched_at": NOW.isoformat(), "published_at": NOW.isoformat(),
               "text": f"independent editorial report from {key}",
               "fixtures": [{"match_id": 10, "home_team": "Inter", "away_team": "Milan",
                             "teams": teams if teams is not None else [team(), team("Milan")]}]},
            **changes}


@pytest.fixture
def service(tmp_path, monkeypatch):
    result = ProbableLineupConsensusService(
        fixture_provider=lambda now: [calendar()],
        official_provider=lambda fixtures, now: [],
        clock=lambda: NOW,
    )
    result.CACHE_PATH = tmp_path / "cache.json"
    result.SNAPSHOT_DIR = tmp_path / "snapshots"
    # Guard against accidental network activity in any test.
    monkeypatch.setattr("requests.get", Mock(side_effect=AssertionError("Network forbidden")))
    return result


def inter(result):
    return result["fixtures"][0]["teams"][0]


def test_anchor_down_calendar_and_other_publisher_still_produce_lineups(service):
    result = service.build_consensus({"sosfanta": source("sosfanta", status="error"), "sky": source()})
    assert result["status"] == "ok"
    assert result["fixtures"][0]["match_id"] == 10
    assert len(inter(result)["starters"]) == 11
    assert inter(result)["starters"][0]["sources_confirming"] == ["sky"]
    assert result["sources"][1]["status"] == "error"


def test_wrong_team_and_unscoped_name_mentions_do_not_confirm(service):
    other = team("Milan", starters=[{"player": "Inter Player 0", "probability": 100}])
    mention = source("gazzetta", teams=[], html="<p>Titolari Inter Player 0</p>")
    result = service.build_consensus({"sky": source(), "wrong": source("wrong", [other]), "gazzetta": mention})
    player = next(p for p in inter(result)["starters"] if p["player"] == "Inter Player 0")
    assert player["sources_confirming"] == ["sky"]
    assert player["probability"] == 80


@pytest.mark.parametrize("change", [
    {"match_id": 99},
    {"kickoff_at": (NOW + timedelta(days=2)).isoformat(), "match_id": None},
    {"home_team": "Roma", "away_team": "Lazio"},
    {"home_team": "Milan", "away_team": "Inter"},
])
def test_wrong_fixture_is_excluded(service, change):
    record = source()
    record["fixtures"][0].update(change)
    assert not inter(service.build_consensus({"sky": record}))["starters"]


@pytest.mark.parametrize("shared", ["text", "canonical_url", "section"])
def test_duplicated_articles_count_once(service, shared):
    first, second = source(), source("gazzetta")
    if shared == "text":
        second["text"] = first["text"]
    elif shared == "canonical_url":
        first["canonical_url"] = second["canonical_url"] = "https://origin.test/article"
    else:
        for record in (first, second):
            record["fixtures"][0]["teams"][0]["evidence_text"] = "Copied report with exactly the same player selections"
    result = service.build_consensus({"sky": first, "gazzetta": second})
    assert inter(result)["coverage"]["eligible_sources"] == 1
    assert all(p["confirmations"] == 1 for p in inter(result)["starters"])


def test_stale_publication_cannot_be_freshened_by_refetch(service):
    stale = source(published_at=(NOW - timedelta(days=4)).isoformat())
    result = service.build_consensus({"sky": stale})
    assert result["status"] == "insufficient_data"
    assert not inter(result)["starters"]
    assert result["sources"][0]["status"] == "stale"


@pytest.mark.parametrize("field", ["published_at", "fetched_at"])
def test_future_source_timestamps_cannot_leak(service, field):
    record = source(**{field: (NOW + timedelta(seconds=1)).isoformat()})
    result = service.build_consensus({"sky": record})
    assert not inter(result)["starters"]
    assert result["sources"][0]["status"] == "invalid_timestamp"


def test_freshness_weights_are_used_and_published_values_remain_distinct(service):
    fresh = source("sky", [team(starters=[{"player": "Player Name", "probability": 100}])])
    older = source("gazzetta", [team(starters=[{"player": "Player Name", "status": "bench"}])],
                   published_at=(NOW - timedelta(hours=12)).isoformat(), weight=500)
    result = service.build_consensus({"sky": fresh, "gazzetta": older})
    player = inter(result)["starters"][0]
    assert player["probability"] == 71.7  # (100 + 15 * .5) / 1.5
    assert player["source_probability"] == 100
    assert player["source_details"]["gazzetta"]["published_probability"] is None
    assert player["source_details"]["gazzetta"]["heuristic_value"] == 15
    assert player["source_details"]["sky"]["heuristic_value"] is None
    assert player["disagreement"]
    assert player["coverage"] == 2
    assert all(s["accuracy_weight"] is None for s in result["sources"])


def test_missing_publication_is_explicit_and_downweighted(service):
    record = source(published_at=None)
    meta = service.build_consensus({"sky": record})["sources"][0]
    assert meta["timestamp_basis"] == "fetched"
    assert meta["weight"] == 0.5


def official(**changes):
    return {**{"match_id": 10, "team": "Inter", "confirmed": True, "formation": "4-3-3",
               "source": "api_football", "collected_at": NOW.isoformat(),
               "starters": [{"player": f"Official Player {i}"} for i in range(11)]}, **changes}


def test_official_lineup_works_even_when_all_editorial_sources_fail(service):
    result = service.build_consensus({"sky": source(status="error")}, official=[official()])
    selected = inter(result)
    assert selected["status"] == "official"
    assert selected["formation"] == "4-3-3"
    assert all(p["probability"] == 100 and p["probability_kind"] == "confirmed" for p in selected["starters"])


@pytest.mark.parametrize("changes", [
    {"match_id": 9}, {"team": "Milan"}, {"confirmed": False},
    {"collected_at": (NOW + timedelta(seconds=1)).isoformat()},
    {"starters": [{"player": "Incomplete"}]},
    {"starters": [{"player": "Duplicate"}] * 11},
])
def test_wrong_historical_future_or_incomplete_official_records_do_not_override(service, changes):
    result = service.build_consensus({"sky": source()}, official=[official(**changes)])
    assert inter(result)["status"] == "probable"
    assert all(p["player"].startswith("Inter") for p in inter(result)["starters"])


def test_calendar_filters_old_non_serie_a_and_completed_matches(service):
    fixtures = [calendar(), calendar(11), calendar(12, competition="Coppa Italia"),
                calendar(13, kickoff_at=(NOW - timedelta(seconds=1)).isoformat()),
                calendar(14, status="completed"),
                calendar(15, kickoff_at=(NOW + timedelta(days=8)).isoformat())]
    result = service.build_consensus({"sky": source()}, fixtures=fixtures)
    assert len(result["fixtures"]) == 1
    assert result["fixtures"][0]["match_ids"] == [10, 11]


def test_no_sources_retains_calendar_without_fabricated_starters(service):
    result = service.build_consensus({})
    assert result["status"] == "insufficient_data"
    assert len(result["fixtures"][0]["teams"]) == 2
    assert all(not t["starters"] and t["notes"] for t in result["fixtures"][0]["teams"])


def test_ordinary_get_never_refreshes_even_without_cache(service):
    service.refresh = Mock(side_effect=AssertionError("Refresh forbidden"))
    result = service.get()
    assert result["status"] == "insufficient_data"
    assert result["warning"] and result["stale"]
    service.refresh.assert_not_called()


def test_old_cache_warning_and_failed_refresh_preserve_last_good(service):
    previous = {"generated_at": (NOW - timedelta(days=2)).isoformat(),
                "fixtures": [{"fixture": "Previous fixture"}], "sources": []}
    original = json.dumps(previous)
    service.CACHE_PATH.write_text(original)
    service.SOURCES = {"sky": {"label": "Sky", "url": "https://example.test", "weight": 1}}
    service._fetch = Mock(return_value=source(status="error"))
    assert service.get()["stale"] and service.get()["warning"]
    result = service.refresh()
    assert result["stale"] and result["fixtures"] == previous["fixtures"]
    assert service.CACHE_PATH.read_text() == original


def test_successful_explicit_refresh_writes_cache_without_network(service):
    service.SOURCES = {"sky": {"label": "Sky", "url": "https://example.test", "weight": 1}}
    service._fetch = Mock(return_value=source())
    result = service.get(refresh=True)
    assert result["status"] == "ok"
    assert service.get()["fixtures"] == result["fixtures"]
    assert len(list(service.SNAPSHOT_DIR.glob("*.json"))) == 1


def test_scoped_html_ignores_other_team_and_prose(service):
    record = source()
    del record["fixtures"]
    record["html"] = """<h2>Inter - Milan</h2><h3>Inter</h3>
        <li>Inter Player 0 80%</li><p>Inter Player 1 should start</p>
        <h3>Milan</h3><li>Inter Player 0 99%</li>
        <h2>Other article</h2><li>Inter Player 2 95%</li>"""
    result = service.build_consensus({"sky": record})
    assert [p["player"] for p in inter(result)["starters"]] == ["Inter Player 0"]
    assert inter(result)["starters"][0]["probability"] == 80


def test_published_xi_order_survives_different_scores(service):
    players = [{"player": f"Position {i}", "probability": 60 + i} for i in range(11)]
    result = service.build_consensus({"sky": source(teams=[team(starters=players)])})
    assert [p["player"] for p in inter(result)["starters"]] == [p["player"] for p in players]


def test_disjoint_partial_reports_never_fabricate_a_full_xi(service):
    first = source("sky", [team(count=6)])
    second = source("gazzetta", [team(starters=[
        {"player": f"Alternative {i}", "probability": 80} for i in range(5)])])
    selected = inter(service.build_consensus({"sky": first, "gazzetta": second}))
    assert len(selected["starters"]) < 11
    assert selected["status"] == "insufficient_data"
    assert selected["roster_disagreement"]
    assert selected["alternatives"]


def test_duplicate_article_keeps_freshest_observation(service):
    older = source("gazzetta", published_at=(NOW - timedelta(hours=12)).isoformat())
    fresh = source("sky", text=older["text"])
    result = service.build_consensus({"gazzetta": older, "sky": fresh})
    assert inter(result)["starters"][0]["sources_confirming"] == ["sky"]
    assert next(s for s in result["sources"] if s["key"] == "gazzetta")["status"] == "duplicate"


def test_match_id_does_not_override_wrong_kickoff(service):
    record = source()
    record["fixtures"][0]["kickoff_at"] = (NOW + timedelta(days=2)).isoformat()
    assert not inter(service.build_consensus({"sky": record}))["starters"]


@pytest.mark.parametrize("stored_source, raw_source, verified, accepted", [
    ("api_football", "api_football", False, True),
    ("sofascore", "sofascore", True, False),
    ("api_football", "sofascore", False, False),
    ("manual", "manual", True, True),
    ("manual", "manual", False, False),
])
def test_local_calendar_and_confirmed_records_are_read_without_importing_data(
        service, monkeypatch, stored_source, raw_source, verified, accepted):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database.models import Match, MatchTeamLineup

    engine = create_engine("sqlite://")
    Match.__table__.create(engine)
    MatchTeamLineup.__table__.create(engine)
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr("app.database.connection.SessionLocal", sessions)
    with sessions() as db:
        db.add(Match(id=10, competition="Serie A", competition_scope="club", is_friendly=False,
                     status="scheduled", home_team="Inter", away_team="Milan",
                     kickoff_at=calendar()["kickoff_at"]))
        db.add(MatchTeamLineup(
            match_id=10, team_name="Inter", confirmed=True, source=stored_source,
            formation="3-5-2", collected_at=NOW.replace(tzinfo=None),
            raw_data={"source": raw_source, "verified": verified, "players": [{"player": {"name": f"Official {i}"}, "substitute": False}
                                  for i in range(11)] +
                                 [{"player": {"name": "Bench"}, "substitute": True}]}))
        db.commit()
    service._fixture_provider = service._local_fixtures
    service._official_provider = service._local_official
    result = service.build_consensus({})
    assert (inter(result)["status"] == "official") is accepted
    if accepted:
        assert len(inter(result)["starters"]) == 11
        assert inter(result)["official_source"] == stored_source
    else:
        assert not inter(result)["starters"]
    engine.dispose()


@pytest.mark.parametrize("version, outdated", [
    ("probable_lineups_consensus_v1.2_editorial_states", True),
    (None, True),
    (ProbableLineupConsensusService.MODEL_VERSION, False),
])
def test_fresh_timestamp_does_not_hide_an_outdated_cache_model(service, version, outdated):
    service.CACHE_PATH.write_text(json.dumps({
        "generated_at": NOW.isoformat(), "model_version": version, "fixtures": [], "sources": [],
    }))
    result = service.get()
    assert result["outdated_model"] is outdated
    assert result["stale"] is outdated
    assert bool(result["warning"]) is outdated


@pytest.mark.parametrize("provider, verified, allowed", [
    ("sofascore", True, False), ("unknown", True, False),
    ("manual", False, False), ("manual", True, True),
    ("manual_verified", True, True), ("api_football", False, True),
])
def test_official_source_policy(service, provider, verified, allowed):
    result = service.build_consensus({}, official=[official(source=provider, verified=verified)])
    assert (inter(result)["status"] == "official") is allowed


def test_api_official_record_takes_priority_over_later_verified_manual(service):
    api = official(collected_at=(NOW - timedelta(minutes=10)).isoformat())
    manual = official(source="manual", verified=True, formation="4-4-2")
    result = service.build_consensus({}, official=[manual, api])
    assert inter(result)["official_source"] == "api_football"
    assert inter(result)["confidence"] == "official"


def test_source_html_can_build_a_full_xi_with_anchor_down(service):
    record = source()
    del record["fixtures"]
    record["html"] = "<h2>Inter - Milan</h2>" + "".join(
        "<h3>" + name + "</h3><h4>3-5-2</h4>" + "".join(
            f"<li>{name} Player {i} 80%</li>" for i in range(11))
        for name in ("Inter", "Milan"))
    result = service.build_consensus({"sky": record, "sosfanta": source("sosfanta", status="error")})
    assert result["status"] == "ok"
    assert inter(result)["formation"] == "3-5-2"
    assert inter(result)["confidence"] == "single_source"


def test_bench_markup_is_not_reconstructed_as_an_xi(service):
    record = source()
    del record["fixtures"]
    record["html"] = """<h2>Inter - Milan</h2><h3>Inter</h3>
        <h4>Panchina</h4><span class="player-name">Bench Person</span>
        <h4>Indisponibili</h4><span class="player-name">Absent Person</span>"""
    result = service.build_consensus({"sky": record})
    assert not inter(result)["starters"]
    assert inter(result)["confidence"] == "insufficient_data"
