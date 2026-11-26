from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from app.services.api_football_bulk_service import ApiFootballBulkService
from app.web import update_all


def policy():
    service=object.__new__(ApiFootballBulkService)
    service.recent_fixture_ids={7}
    return service


def cached(age, response=None):
    return {'fetched_at':datetime.now(timezone.utc)-age,'status':'complete','response':response or []}


def test_incremental_keeps_old_finished_matches_and_refreshes_recent_results():
    now=datetime.now(timezone.utc)
    old=[{'fixture':{'date':(now-timedelta(days=30)).isoformat(),'status':{'short':'FT'}},'lineups':[{},{}],'players':[{},{}]}]
    recent=[{'fixture':{'date':(now-timedelta(days=1)).isoformat(),'status':{'short':'FT'}}}]
    service=policy()
    assert not service.cache_expired('fixtures',{'ids':'1-2'},cached(timedelta(days=100),old))
    assert service.cache_expired('fixtures',{'id':7},cached(timedelta(days=1),recent))
    assert not service.cache_expired('fixtures',{'id':7},cached(timedelta(minutes=5),recent))
    partial=[{'fixture':old[0]['fixture']}]
    assert service.cache_expired('fixtures',{'id':1},cached(timedelta(days=100),partial))
    assert not service.cache_expired('fixtures/statistics',{'fixture':8},cached(timedelta(days=100)))
    assert service.cache_expired('fixtures/statistics',{'fixture':7},cached(timedelta(days=1)))


def test_changing_tables_refresh_and_historical_aggregates_remain_cached():
    service=policy();now=datetime.now(timezone.utc);current=now.year-int(now.month<7)
    assert service.cache_expired('standings',{'season':current},cached(timedelta(hours=2)))
    assert not service.cache_expired('standings',{'season':current},cached(timedelta(minutes=5)))
    assert not service.cache_expired('players',{'season':current-1},cached(timedelta(days=100)))
    assert service.cache_expired('players/squads',{'team':1},cached(timedelta(days=2)))
    assert not service.cache_expired('trophies',{'player':1},cached(timedelta(days=2)))


def test_default_update_uses_one_sports_source_without_network(monkeypatch):
    import sys
    import app.collectors.api_football.client as client
    commands=[]
    monkeypatch.setattr(sys,'argv',['update_all','--season','2026-2027'])
    monkeypatch.setattr(client.ApiFootballClient,'require_configured',lambda self:None)
    monkeypatch.setattr(update_all.LocalRetentionService,'cleanup',lambda self:{'removed_count':0,'reclaimed_bytes':0})
    monkeypatch.setattr(update_all.subprocess,'run',lambda command,**kw:commands.append(command) or SimpleNamespace(returncode=0))
    assert update_all.main()==0
    assert len(commands)==2 and all(c[1]=='import_api_football_full.py' and '--incremental' in c for c in commands)
    assert '--all-competitions' in commands[1]
    assert not any('collect-league' in c for c in commands)
