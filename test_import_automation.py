"""Focused offline regression checks for imports, editorial parsing and admin boundaries."""
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.services.import_automation_service import validate_config, next_slot, ROME
from app.services.probable_editorial_parsers import parse_sky, parse_corriere, parse_fantamaster
from app.services.probable_player_names import player_aliases


class ImportConfigTests(unittest.TestCase):
    def test_rejects_unbounded_or_unknown_work(self):
        for value in ({"sources":[]},{"sources":["shell"]},{"max_requests":7501},{"days":0},{"days":True},{"event_limit":99}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_config(value)
        config=validate_config({"sources":["probable_lineups"]})
        self.assertEqual(config["max_requests"],7500)
        self.assertEqual(config["sources"],["probable_lineups"])

    def test_next_slot_skips_nonexistent_dst_time(self):
        schedule={"weekdays":[6],"times":["02:30"]}
        now=datetime(2027,3,27,23,tzinfo=timezone.utc)
        slot=next_slot(schedule,now)
        self.assertEqual(slot.astimezone(ROME).date().isoformat(),"2027-04-04")

    def test_daily_slots_and_weekday_rollover(self):
        schedule={"weekdays":[0,1,2,3,4],"times":["08:00","15:00","23:30"]}
        now=datetime(2026,11,27,15,tzinfo=ROME)
        self.assertEqual(next_slot(schedule,now).astimezone(ROME).strftime("%H:%M"),"23:30")
        now=datetime(2026,11,27,23,31,tzinfo=ROME)
        self.assertEqual(next_slot(schedule,now).astimezone(ROME).isoformat(),"2026-11-30T08:00:00+01:00")


class SourceParserTests(unittest.TestCase):
    def test_sky_only_reads_starters(self):
        html='''<div class="ftbl__predicted-lineups-hp"><label data-team-name="Roma"></label><label data-team-name="Milan"></label>
        <table class="ftbl__report-tabs-panel"><tr><td class="ftbl__report-tabs-panel__header-td">Titolari</td></tr>
        <tr data-panel-left><td class="ftbl__match-formation-player--name">Svilar</td></tr>
        <tr data-panel-right><td class="ftbl__match-formation-player--name">Maignan</td></tr>
        <tr><td class="ftbl__report-tabs-panel__header-td">Riserve</td></tr>
        <tr data-panel-left><td class="ftbl__match-formation-player--name">Gollini</td></tr></table></div>'''
        result=parse_sky(html)
        self.assertEqual([p["player"] for p in result[0]["teams"][0]["starters"]],["Svilar"])

    def test_short_names_do_not_merge_ambiguous_players(self):
        rows=[("a",1,{"starters":[{"player":"Martinez"},{"player":"Lautaro Martinez"},{"player":"Josep Martinez"},
                                     {"player":"Pulisic C."},{"player":"Christian Pulisic"},{"player":"Barella N."},{"player":"Barella"}]})]
        aliases=player_aliases(rows)
        self.assertNotIn("martinez",aliases)
        self.assertEqual(aliases["pulisic c"],"christian pulisic")
        self.assertEqual(aliases["barella n"],"barella")

    def test_fantamaster_requires_eleven_explicit_slots(self):
        players="; ".join("Player"+str(i) for i in range(11))
        html="<p>ROMA (4-3-3): "+players+"</p><p>MILAN (4-3-3): "+players+"</p>"
        result=parse_fantamaster(html)
        self.assertEqual(len(result),1)
        self.assertEqual(len(result[0]["teams"][0]["starters"]),11)
        self.assertEqual(parse_fantamaster("<p>ROMA (4-3-3): One; Two.</p>"),[])


class AdminImportBoundaryTests(unittest.TestCase):
    def test_anonymous_basic_premium_admin_and_suspended(self):
        from fastapi import HTTPException
        from fastapi.testclient import TestClient
        from app.web.main import app
        from app.services.auth_service import AuthService
        fake=MagicMock()
        fake.schedules.return_value=[]
        fake.history.return_value=[]
        fake.source_activity.return_value=[]
        fake.launch.return_value={"id":"test","status":"queued"}
        with patch("app.web.import_automation_routes.service",fake), patch("app.web.main.AnalyticsService.record"), patch.object(AuthService,"provider",return_value="local"):
            client=TestClient(app)
            for role,plan,expected in [(None,None,401),("user","basic",403),("user","premium",403),("admin","premium",200)]:
                user={"id":1,"role":role,"plan":plan} if role else None
                with self.subTest(role=role,plan=plan), patch.object(AuthService,"user_from_request",return_value=user):
                    self.assertEqual(client.get("/api/admin/imports").status_code,expected)
                    response=client.post("/api/admin/imports/runs",json={"config":{"sources":["probable_lineups"]}})
                    self.assertEqual(response.status_code,202 if role=="admin" else expected)
            with patch.object(AuthService,"user_from_request",side_effect=HTTPException(401,"Sessione sospesa")):
                self.assertEqual(client.get("/api/admin/imports").status_code,401)
                self.assertEqual(client.post("/api/admin/imports/runs",json={}).status_code,401)
        self.assertEqual(fake.launch.call_count,1)


class WorkflowResultTests(unittest.TestCase):
    def test_source_failure_preserves_later_success(self):
        from app.services.import_workflow_executor import execute_workflow
        lock,reader=MagicMock(),MagicMock()
        lock.execute.return_value.scalar.return_value=True
        reader.execute.return_value.mappings.return_value.one.return_value={
            "status":"queued","season":"2026-2027","config":{"sources":["api_football","probable_lineups"]}}
        first,second=MagicMock(),MagicMock()
        first.__enter__.return_value=lock
        second.__enter__.return_value=reader
        storage=MagicMock()
        with patch("app.services.import_workflow_executor.engine.connect",side_effect=[first,second]), \
             patch("app.services.import_workflow_executor.signal.signal"), \
             patch("app.services.import_workflow_executor.ResponseCache.clear_prefix"), \
             patch("app.services.import_workflow_executor.run_stage",side_effect=[RuntimeError("provider"),{"status":"completed"},{"status":"completed"}]):
            code=execute_workflow(storage,"run")
        final=storage.update.call_args.kwargs
        self.assertEqual(code,1)
        self.assertEqual(final["status"],"partial")
        self.assertEqual([s["status"] for s in final["stages"]],["failed","completed","completed"])


class RecentApiScopeTests(unittest.TestCase):
    def test_recent_refresh_never_exceeds_team_match_limit(self):
        from app.services.api_football_recent_service import ApiFootballRecentService
        now=datetime.now(timezone.utc)
        year=now.year-int(now.month<7)
        season=str(year)+"-"+str(year+1)
        teams=[{"team":{"id":i,"name":"Team"+str(i)}} for i in (1,2,3)]
        fixtures=[]
        # Team 1 appears repeatedly; choosing games for other teams must not
        # make its own limit grow beyond one.
        for fid,home,away in [(10,1,2),(11,1,3),(12,2,3)]:
            fixtures.append({"fixture":{"id":fid,"timestamp":int(now.timestamp())-fid*100,
                "date":datetime.fromtimestamp(int(now.timestamp())-fid*100,timezone.utc).isoformat(),
                "status":{"short":"FT"}},"league":{"id":135,"season":year,"name":"Serie A"},
                "teams":{"home":{"id":home},"away":{"id":away}},"goals":{}})
        service=object.__new__(ApiFootballRecentService)
        service.days,service.event_limit,service.team_limit,service.include_cups=7,1,None,False
        service.store,service.importer=MagicMock(),MagicMock()
        service.fetch=MagicMock(side_effect=[(teams,"teams"),(fixtures,"fixtures")])
        service.simple=MagicMock()
        service.standings=MagicMock()
        service.players=MagicMock()
        service.emit=MagicMock()
        selected=[]
        service.fixture_details=lambda season,ids,**kwargs:selected.extend(ids)
        service.stage=lambda season,name,action:action()
        service.season(season)
        counts={}
        for row in fixtures:
            if row["fixture"]["id"] in selected:
                for side in ("home","away"):
                    team=row["teams"][side]["id"]
                    counts[team]=counts.get(team,0)+1
        self.assertTrue(selected)
        self.assertTrue(all(count<=1 for count in counts.values()))

if __name__=="__main__":
    unittest.main()
