"""Regression tests for persistent results, paging and safe editorial-cache reads."""
from unittest.mock import MagicMock, patch
import json
import pytest
from app.services.derived_result_service import DerivedResultService
from app.services.result_page_service import result_page, sort_rows, parse_sort_rules
from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService


def test_pages_preserve_global_order_and_do_not_overlap():
    rows=[{"player":str(i),"minutes":i} for i in range(95)]
    rows=sort_rows(rows,[{"field":"minutes","order":"desc"}])
    a,b=result_page(rows,1,40),result_page(rows,2,40)
    assert a["total"]==95 and a["pages"]==3
    assert len(a["rows"])==40 and b["rows"][0]["minutes"]==54
    assert not set(r["player"] for r in a["rows"]) & set(r["player"] for r in b["rows"])


def test_filtering_happens_before_paging():
    rows=[{"position":"forward","minutes":0}]*50+[{"position":"defender","minutes":90}]*45
    result=result_page(rows,2,40,position="defender",played_only=True)
    assert result["total"]==45 and len(result["rows"])==5


def test_nested_qa_sort_and_missing_values_last():
    rows=[{"player":"A","qa_scenarios":{"rating_55":{"change":None}}},
          {"player":"B","qa_scenarios":{"rating_55":{"change":-2}}},
          {"player":"C","qa_scenarios":{"rating_55":{"change":1}}}]
    ordered=sort_rows(rows,[{"field":"qa_scenarios.rating_55.change","order":"asc"}])
    assert [r["player"] for r in ordered]==["B","C","A"]


@pytest.mark.parametrize("raw", ['{}','[{"field":"bad","order":"desc"}]','null','[1]'])
def test_sort_validation(raw):
    with pytest.raises(ValueError):
        parse_sort_rules(raw,{"minutes"})


def test_persistent_hit_does_not_recompute():
    engine=MagicMock();connection=engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.first.return_value=({"eleven":[1,2]},)
    compute=MagicMock()
    with patch("app.services.derived_result_service.engine",engine), patch.object(DerivedResultService,"_version",return_value="v1"):
        assert DerivedResultService.get_or_compute("test",{},compute)=={"eleven":[1,2]}
    compute.assert_not_called()


def test_import_finishing_during_calculation_is_not_cached():
    engine=MagicMock();connection=engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.first.return_value=None
    with patch("app.services.derived_result_service.engine",engine), patch.object(DerivedResultService,"_version",side_effect=["old","new"]):
        assert DerivedResultService.get_or_compute("race",{},lambda:[1])==[1]
    engine.begin.return_value.__enter__.return_value.execute.assert_not_called()


def test_cached_lineups_are_marked_stale_without_fetching(tmp_path,monkeypatch):
    cache=tmp_path/"lineups.json";cache.write_text(json.dumps({"generated_at":"2020-01-01T00:00:00+00:00","fixtures":[{"fixture":"A-B"}],"sources":[]}))
    service=ProbableLineupConsensusService();monkeypatch.setattr(service,"CACHE_PATH",cache)
    with patch.object(service,"_fetch") as fetch:
        data=service.get_cached()
    assert data["stale"] and data["warning"] and data["fixtures"]
    fetch.assert_not_called()


def test_failed_refresh_preserves_last_good_cache(tmp_path,monkeypatch):
    cache=tmp_path/"lineups.json";original=json.dumps({"generated_at":"2020-01-01T00:00:00+00:00","fixtures":[{"fixture":"A-B"}],"sources":[]});cache.write_text(original)
    service=ProbableLineupConsensusService();monkeypatch.setattr(service,"CACHE_PATH",cache)
    monkeypatch.setattr(service,"SOURCES",{"sosfanta":{"label":"Test","url":"https://example.test","weight":1}})
    with patch.object(service,"_fetch",return_value={"status":"error","text":"","html":""}):
        result=service.refresh()
    assert result["stale"] and result["fixtures"]
    assert cache.read_text()==original
