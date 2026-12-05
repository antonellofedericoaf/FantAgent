"""Saved VT90 remains readable during source-version changes and active imports."""
import io
from unittest.mock import patch,MagicMock
import unittest
from openpyxl import load_workbook
from app.services.vt90_view_service import Vt90ViewService
from app.services.vt90_service import Vt90Service
from app.services.vt90_export_service import Vt90ExportService,STANDARD_HEADERS
from app.services.derived_result_service import DerivedResultService,SnapshotPending
from app.services.auth_service import AuthService
from vt90_integration_test import export_row
from test_league_simulator import SimulatorDatabaseCase


class ArchiveStore:
    def __init__(self):
        self.stale=True
        self.calls=[]
    def records(self,season,*,allow_stale=False):
        self.calls.append(allow_stale)
        if self.stale and not allow_stale:
            return []
        return [export_row(player_id=i,player="Archive "+str(i),match_id=100+i,round=11 if i%2 else 12,
            is_stale=self.stale,calculated_at="2026-11-26T17:55:26+01:00") for i in range(1,47)]
    def has_source_data(self,season):
        return False
    def archive_status(self,season,records):
        return {"status":"updating" if self.stale else "ready","is_stale":self.stale,
            "calculated_at":"2026-11-26T17:55:26+01:00",
            "message":"Importazione in corso. Visualizzi i voti già salvati." if self.stale else ""}
    aggregate=staticmethod(Vt90Service.aggregate)
    metadata=staticmethod(Vt90Service.metadata)


class HistoryViewTests(unittest.TestCase):
    def test_dashboard_returns_saved_history_without_recompute_or_complete_sources(self):
        store=ArchiveStore();view=Vt90ViewService(store,allow_stale=True)
        with patch.object(DerivedResultService,"get_or_compute") as compute:
            catalogue=view.catalogue("2025-2026")
            page=view.page("2025-2026",page=2,page_size=40)
        compute.assert_not_called()
        self.assertEqual(catalogue["rounds"],[11,12])
        self.assertEqual((page["total"],len(page["rows"])),(46,6))
        self.assertTrue(page["snapshot"]["is_stale"])
        self.assertTrue(page["rows"][0]["is_stale"])
        self.assertIn("già salvati",page["snapshot"]["message"])

    def test_strict_consumers_do_not_silently_use_archived_votes(self):
        store=ArchiveStore()
        self.assertEqual(Vt90ViewService(store).available("2026-2027"),[])
        self.assertEqual(store.calls,[False])

    def test_history_filters_still_apply_before_pagination(self):
        view=Vt90ViewService(ArchiveStore(),allow_stale=True)
        page=view.page("2025-2026",mode="matches",round_number=11,player="Archive 1",page_size=30)
        self.assertEqual(page["total"],6)
        self.assertTrue(all(r["round"]==11 for r in page["rows"]))
        self.assertEqual(view.page("2025-2026",mode="matches",round_number=10)["total"],0)

    def test_archive_status_does_not_schedule_recomputation_during_an_import(self):
        store=Vt90Service(engine=MagicMock())
        connection=store.engine.connect.return_value.__enter__.return_value
        connection.execute.return_value.scalar.return_value=True
        records=[{"is_stale":True,"calculated_at":"2026-11-26T17:55:26+01:00"}]
        with patch.object(store,"version",return_value="new"),patch.object(store,"has_source_data") as source,\
             patch.object(DerivedResultService,"enqueue") as enqueue:
            info=store.archive_status("2025-2026",records)
        enqueue.assert_not_called();source.assert_not_called()
        self.assertIn("Importazione in corso",info["message"])

    def test_archive_requests_refresh_once_sources_are_available_and_import_is_idle(self):
        store=Vt90Service(engine=MagicMock())
        store.engine.connect.return_value.__enter__.return_value.execute.return_value.scalar.return_value=False
        with patch.object(store,"version",return_value="new"),patch.object(store,"has_source_data",return_value=True),\
             patch.object(DerivedResultService,"enqueue") as enqueue:
            store.archive_status("2025-2026",[{"is_stale":True}])
        enqueue.assert_called_once_with("vt90-ratings",{"season":"2025-2026"},"new")

    def test_first_prepare_reloads_rows_instead_of_returning_an_empty_catalogue(self):
        store=ArchiveStore();store.stale=False
        rows=store.records("2025-2026",allow_stale=True)
        store.records=MagicMock(side_effect=[[],rows])
        store.has_source_data=lambda season:True
        with patch.object(DerivedResultService,"get_or_compute",return_value={"rated":46}):
            data=Vt90ViewService(store,allow_stale=True).catalogue("2025-2026")
        self.assertEqual(data["rated"],46)
        store.records=MagicMock(return_value=[])
        with patch.object(DerivedResultService,"get_or_compute",return_value={"rated":0}),self.assertRaises(SnapshotPending):
            Vt90ViewService(store,allow_stale=True).catalogue("2025-2026")

    def test_profile_summary_and_game_metrics_retain_archived_votes(self):
        from app.services.player_profile_service import summarize
        store=Vt90Service()
        rows=[{"player_id":166,"match_id":100,"date":"08.11.26","home_team":"A","away_team":"B",
               "played":True,"starter":True,"minutes":90,"goals":0,"assists":0,"rating":7}]
        lookup={(166,100):{"vt90":7.1,"vt90_calibrated":7.3,"vt90_is_stale":True,
                "vt90_calculated_at":"2026-11-26T17:55:26+01:00","vt90_status":"rated",
                "vt90_model_version":store.MODEL_VERSION,"vt90_coverage":.9}}
        store.enrich(rows,"2026-2027",player_id=166,lookup=lookup)
        summary=summarize(rows)
        self.assertEqual(summary["vt90"],7.1)
        self.assertEqual(summary["vt90_calibrated"],7.1)
        self.assertEqual(summary["vt90_sample_size"],1)
        self.assertTrue(summary["vt90_is_stale"])
        self.assertTrue(rows[0]["vt90_is_stale"])
        rows.append({"played":True,"starter":False,"minutes":10,"vt90":None,"vt90_calibrated":None})
        self.assertEqual(summarize(rows)["vt90"],7.1)

    def test_exports_keep_standard_columns_and_label_stale_rows(self):
        rows=ArchiveStore().records("2025-2026",allow_stale=True)[:1]
        csv=Vt90ExportService.csv(rows).decode("utf-8-sig")
        self.assertIn("Aggiornamento VT90",csv)
        self.assertIn("Da aggiornare",csv)
        workbook=load_workbook(io.BytesIO(Vt90ExportService.excel(rows,"2025-2026",11)))
        self.assertEqual([c.value for c in workbook["Fantacalcio"][6]],STANDARD_HEADERS)
        self.assertEqual(workbook["Tattica90"]["I2"].value,"Da aggiornare")
        self.assertIn("Aggiornamento",dict(workbook["Regolamento"].values))


class HistoryApiTests(SimulatorDatabaseCase):
    def setUp(self):
        super().setUp()
        self.store=ArchiveStore()
        self.store.engine=self.engine
        self.view_patch=patch("app.web.vt90_routes.Vt90ViewService",
            side_effect=lambda **options:Vt90ViewService(self.store,**options))
        self.view_patch.start();self.addCleanup(self.view_patch.stop)

    def test_historical_catalogue_ratings_export_and_authorization(self):
        for uid,expected in [(None,401),(501,200),(503,200),(502,200),(504,403)]:
            self.client.cookies.clear()
            if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            for path in ["/api/vt90/catalogue?season=2025-2026",
                         "/api/vt90/ratings?season=2025-2026&mode=matches&round=11",
                         "/api/vt90/export?season=2025-2026&format=csv&mode=matches&round=11"]:
                response=self.client.get(path)
                wanted=400 if expected==200 and uid!=502 and "/export" in path else expected
                self.assertEqual(response.status_code,wanted,response.text[:150])
                if expected==200 and "/export" not in path:
                    self.assertEqual(response.json()["publication_mode"],"admin_preview" if uid==502 else "official")
                    self.assertEqual(response.json()["snapshot"]["is_stale"],uid==502)
                    if uid==502:
                        if "/catalogue" in path:self.assertIn(11,response.json()["rounds"])
                    else:
                        if "/catalogue" in path:self.assertEqual(response.json()["rounds"],[])
                if uid==502 and "/export" in path:self.assertIn("AnteprimaAdmin",response.headers["content-disposition"])

    def test_historical_detail_uses_official_votes_for_participants(self):
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        official={"player_id":1,"match_id":101,"vt90":6.1,"appearance":"played"}
        with patch("app.services.vt90_publication_service.Vt90PublicationService.official",return_value=official) as read:
            response=self.client.get("/api/vt90/players/1/matches/101?season=2025-2026")
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["vt90"],6.1)
        read.assert_called_once_with("2025-2026",101,1)

    def test_admin_detail_can_read_saved_preview_during_refresh(self):
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))
        detail={**self.store.records("2025-2026",allow_stale=True)[0],"is_stale":True}
        with patch("app.web.vt90_routes.Vt90Service.detail",return_value=detail) as read:
            response=self.client.get("/api/vt90/players/1/matches/101?season=2025-2026")
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()["is_stale"])
        read.assert_called_once_with("2025-2026",1,101,allow_stale=True)


if __name__=="__main__":
    unittest.main()
