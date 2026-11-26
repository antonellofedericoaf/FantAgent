from types import SimpleNamespace
from sqlalchemy.orm import Session
from football_profile_test import archive
import app.services.dashboard_service as dashboard


def test_team_options_use_season_membership_and_keep_opponents_in_storage(archive,monkeypatch):
    c,_=archive
    c.exec_driver_sql("INSERT INTO teams(id,name,league) VALUES(2,'Cup Opponent','Other League'),(3,'Relegated Club','Serie A')")
    seasons=[]
    def league(name,season=None):
        seasons.append(season)
        return [SimpleNamespace(name='Test Club')]
    monkeypatch.setattr(dashboard,'ApiFootballTeamResolver',lambda:SimpleNamespace(league=league))
    monkeypatch.setattr(dashboard,'SessionLocal',lambda:Session(bind=c,join_transaction_mode='create_savepoint'))
    rows=dashboard.DashboardService().teams('2026-2027')
    assert [r['name'] for r in rows]==['Test Club']
    assert rows[0]['is_serie_a'] and rows[0]['league']=='Serie A'
    assert seasons==['2026-2027']
    assert c.exec_driver_sql('SELECT COUNT(*) FROM teams').scalar()==3
