
"""Publication uses immutable official votes and never exposes administrative notes."""
from copy import deepcopy
from unittest.mock import patch
from fastapi import HTTPException
from managed_league_test_support import *
from app.services.vt90_publication_service import Vt90PublicationService as Publications
from app.services.vt90_view_service import Vt90ViewService
from app.services.vt90_service import Vt90Service
from app.services.vt90_official_records import public_player

class PublicationTests(ManagedLeagueDatabaseCase):
    def source(self):
        # Read an existing finished match; publication itself goes only to the disposable schema.
        with self.engine.connect() as c:
            match=one(c,"""SELECT m.id FROM matches m WHERE m.football_season='2026-2027' AND m.id=4488""")
        return Publications.preview("2026-2027",match["id"])

    def test_real_post_match_quality_snapshot_and_idempotent_publish(self):
        preview=self.source()
        if not preview["ready"] and all("ricalcolo VT90 aggiornato necessario" in issue for issue in preview["issues"]):
            from app.services.import_automation_service import ImportAutomationService
            if any(r["status"] in {"queued","running"} for r in ImportAutomationService().history()):
                self.skipTest("Sorgente reale in aggiornamento: pubblicazione correttamente bloccata fino al ricalcolo.")
        self.assertTrue(preview["ready"],preview["issues"])
        self.assertGreaterEqual(sum(p["appearance"]=="played" for p in preview["players"]),22)
        result=Publications.publish("2026-2027",4488,self.admin,preview["fingerprint"],preview["automatic_ack"])
        again=Publications.publish("2026-2027",4488,self.admin,preview["fingerprint"],preview["automatic_ack"])
        self.assertEqual(result["revision"],1);self.assertTrue(again["unchanged"])
        records=Vt90ViewService(Vt90Service(self.engine),official_only=True).select("2026-2027","matches")
        self.assertGreater(len(records),22)
        self.assertTrue(all(r["match_id"]==4488 for r in records))
        player=next(p for p in preview["players"] if p["vt90"] is not None)
        official=Publications.official("2026-2027",4488,player["player_id"])
        self.assertEqual(official["vt90"],player["vt90"])

    def test_preview_changed_fingerprint_requires_new_review(self):
        preview=self.source()
        with self.assertRaises(HTTPException) as error:
            Publications.publish("2026-2027",4488,self.admin,"0"*64,preview["automatic_ack"])
        self.assertEqual(error.exception.status_code,409)
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM vt90_publications").scalar(),0)

    def test_missing_stats_or_unresolved_drafts_cannot_publish(self):
        actual=self.source()
        blocked={**actual,"ready":False,"issues":["Statistiche incomplete"],"_payload":{}}
        with patch("app.services.vt90_publication_service.fixture_preview",return_value=blocked):
            with self.assertRaises(HTTPException):
                Publications.publish("2026-2027",4488,self.admin,actual["fingerprint"],actual["automatic_ack"])
        with self.assertRaises(HTTPException):Publications.official("2026-2027",4488,1)

    def test_full_notes_never_leave_official_adapter(self):
        raw={"vt90":5,"inputs":{"eventi_manuali":[{"note_opzionali":"PRIVATE"}],"gol_totali":0},
             "breakdown":{"eventi_manuali":[{"note_opzionali":"PRIVATE"}],"delta_manuale":-.7,"base":6,"avanzate":{"esclusioni":["PRIVATE"]}}}
        safe=public_player(raw)
        self.assertNotIn("PRIVATE",dump(safe))
        self.assertEqual(safe["published_adjustment_total"],-.7)
        self.assertIn("PRIVATE",dump(raw))

    def test_public_table_excludes_unpublished_raw_ratings(self):
        self.client.cookies.clear()
        with self.engine.begin() as c:run(c,'UPDATE site_access_settings SET pages=CAST(:j AS jsonb)',j=dump({"vt90":{"guest":True}}))
        response=self.client.get("/api/vt90/ratings?season=2026-2027")
        self.assertEqual(response.status_code,200,response.text[:300])
        self.assertEqual(response.json()["total"],0)
        self.assertEqual(response.json()["snapshot"]["status"],"waiting_validation")

    def test_non_admin_cannot_publish(self):
        self.assertEqual(self.client.post("/api/admin/vt90-publication/matches/4488?season=2026-2027",
            json={"fingerprint":"0"*64,"automatic_ack":[]}).status_code,403)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/admin/vt90-publication/matches?season=2026-2027&round=13").status_code,401)
