"""Tuesday full-refresh and official publication gates for manual and automatic scoring."""
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from fastapi import HTTPException
from managed_league_test_support import *
from app.services.managed_league_readiness import calculation_statuses,round_status
from app.services.managed_league_results import calculate

class CalculationReadinessTests(ManagedLeagueDatabaseCase):
    def setUp(self):
        super().setUp();self.league();self.assign();self.calendar();self.due();self.publish_fake()
        self.now=datetime(2026,12,8,11,tzinfo=timezone.utc)
        self.finish=datetime(2026,12,8,9,tzinfo=timezone.utc)
        for i,f in enumerate(self.games):f.update(kickoff=datetime(2026,12,7,18,tzinfo=timezone.utc)+timedelta(minutes=i),status="FT")
        self.clock=patch("app.services.managed_league_readiness.utc_now",return_value=self.now);self.clock_mock=self.clock.start();self.addCleanup(self.clock.stop)
        with self.engine.begin() as c:
            run(c,"UPDATE import_workflow_runs SET started_at=:start,finished_at=:end",start=self.finish-timedelta(hours=1),end=self.finish)
            run(c,"UPDATE vt90_publications SET published_at=:d",d=self.finish+timedelta(hours=1))

    def status(self,number=14):
        with self.engine.connect() as c:return calculation_statuses(c,"2026-2027",[number])[number]

    def test_only_current_round_after_complete_refresh(self):
        self.assertTrue(self.status()["can_calculate"])
        future=[{**f,"round":15,"external_id":"next"+f["external_id"],"kickoff":self.now+timedelta(days=3),"status":"NS"} for f in self.games]
        self.games.extend(future)
        self.assertFalse(self.status(15)["can_calculate"]);self.assertFalse(self.status(13)["can_calculate"])
        self.assertTrue(self.status(14)["current"])

    def test_last_match_not_finished_and_monday_are_blocked(self):
        self.games[-1]["status"]="2H"
        self.assertFalse(self.status()["can_calculate"])
        self.games[-1]["status"]="FT"
        self.clock_mock.return_value=datetime(2026,12,7,22,tzinfo=timezone.utc)
        self.assertIn("martedì",self.status()["reason"])

    def test_partial_failed_limited_or_missing_recompute_cannot_unlock(self):
        for status in ["running","partial","failed","interrupted"]:
            with self.engine.begin() as c:run(c,"UPDATE import_workflow_runs SET status=:a",a=status)
            self.assertFalse(self.status()["can_calculate"],status)
        with self.engine.begin() as c:
            run(c,"UPDATE import_workflow_runs SET status='completed',config=jsonb_set(config,'{team_limit}','1')")
        self.assertFalse(self.status()["can_calculate"])
        with self.engine.begin() as c:
            run(c,"UPDATE import_workflow_runs SET config=config-'team_limit',stages=CAST(:j AS jsonb)",j=dump([{"source":k,"status":"completed"} for k in ["api_football","sofascore","diretta","fantacalcio"]]))
        self.assertFalse(self.status()["can_calculate"])

    def test_single_source_update_is_not_full_refresh(self):
        with self.engine.begin() as c:
            run(c,"UPDATE import_workflow_runs SET config=CAST(:j AS jsonb)",j=dump({"sources":["fantacalcio"]}))
        self.assertIn("aggiornamento completo",self.status()["reason"])

    def test_missing_publication_and_changed_old_publication_are_blocked(self):
        with self.engine.begin() as c:run(c,"DELETE FROM vt90_publications WHERE match_id=:m",m=self.games[-1]["match_id"])
        self.assertFalse(self.status()["can_calculate"])

    def test_unchanged_official_votes_remain_valid_after_refresh_without_forced_new_revision(self):
        with self.engine.begin() as c:run(c,"UPDATE vt90_publications SET published_at=:d",d=self.finish-timedelta(days=1))
        mids={f["match_id"]:i for i,f in enumerate(self.games)}
        def preview(c,s,mid):return {"ready":True,"fingerprint":str(mids[mid])+":1"}
        with patch("app.services.vt90_publication_service.fixture_preview",side_effect=preview):
            self.assertTrue(self.status()["can_calculate"])
        with patch("app.services.vt90_publication_service.fixture_preview",return_value={"ready":True,"fingerprint":"changed"}):
            self.assertFalse(self.status()["can_calculate"])

    def test_reimport_after_full_refresh_requires_another_complete_cycle(self):
        import app.services.managed_league_readiness as module
        actual=module.rows
        def queried(c,sql,**params):
            if "SELECT DISTINCT ON(payload->'fixture'->>'id') imported_at" in sql:return [{"imported_at":self.finish+timedelta(hours=2)}]
            return actual(c,sql,**params)
        with patch.object(module,"rows",side_effect=queried):self.assertIn("Nuovi dati",self.status()["reason"])

    def test_postponed_vote_policy_preserved(self):
        self.games[-1]["status"]="PST"
        with self.engine.begin() as c:run(c,"DELETE FROM vt90_publications WHERE match_id=:m",m=self.games[-1]["match_id"])
        state=self.status()
        self.assertFalse(round_status(state,{"postponed_policy":"wait"},self.now-timedelta(days=4),now=self.now)["can_calculate"])
        self.assertTrue(round_status(state,{"postponed_policy":"office_after_48h"},self.now-timedelta(days=4),now=self.now)["can_calculate"])

    def test_direct_and_http_calculation_cannot_bypass_refresh_gate(self):
        with self.engine.begin() as c:run(c,"UPDATE import_workflow_runs SET status='partial'")
        with self.engine.begin() as c,self.assertRaises(HTTPException):calculate(c,self.lid,self.sid,self.rid,self.owner)
        response=self.client.post(f"/api/leagues/{self.lid}/seasons/{self.sid}/rounds/{self.rid}/calculate",json={"recalculate":False})
        self.assertEqual(response.status_code,409)
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM league_results").scalar(),0)

    def test_view_exposes_the_same_gate_as_calculation(self):
        view=Leagues.view(self.lid,self.sid,self.owner)
        self.assertTrue(view["competitions"][0]["rounds"][0]["calculation_status"]["can_calculate"])
        with self.engine.begin() as c:run(c,"UPDATE import_workflow_runs SET status='partial'")
        view=Leagues.view(self.lid,self.sid,self.owner)
        self.assertFalse(view["competitions"][0]["rounds"][0]["calculation_status"]["can_calculate"])

if __name__=="__main__":unittest.main()
