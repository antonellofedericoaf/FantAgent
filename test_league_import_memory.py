"""Repeated-file corrections stay private and round scoped; name associations cross rounds."""
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_league_simulator import SimulatorDatabaseCase,export_bytes
from app.services.auth_service import AuthService
from app.web.main import app


class RememberedImportTests(SimulatorDatabaseCase):
    def setUp(self):
        super().setUp()
        self.same_content=export_bytes()

    def upload_same(self,content=None,client=None):
        response=(client or self.client).post("/api/league-simulator/upload?filename=round.xlsx",
                                               content=self.same_content if content is None else content)
        self.assertEqual(response.status_code,201,response.text)
        return response.json()["id"]

    def confirm(self,key):
        options=self.options(automatic=True,assignments={"0-home-0":1},
                             corrections={"0-home-0":{"vote":7,"fantasy_vote":7,"source_confirmed":True}},
                             team_corrections={"0-home":{"total":67}})
        result=self.client.post(f"/api/league-simulator/{key}/calculate",json=options)
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(result.json()["results"][0]["complete"],result.json())
        return options

    def test_same_file_restores_confirmations_and_card_stays_reviewed(self):
        first=self.upload_same();self.confirm(first)
        second=self.upload_same()
        prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options()).json()
        self.assertEqual(prepared["remembered_file_corrections"]["corrections"]["0-home-0"]["vote"],7)
        response=self.client.post(f"/api/league-simulator/{second}/calculate",json=self.options(automatic=True))
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()["results"][0]
        self.assertTrue(result["complete"],result["issues"])
        self.assertEqual(result["home"]["players"][0]["vote"],7)
        self.assertEqual(result["home"]["original_total"],67)
        card=self.client.post(f"/api/league-simulator/{second}/card",json=self.options(automatic=True,snapshot_token=result["snapshot_token"]))
        self.assertEqual(card.status_code,200,card.text if card.status_code!=200 else "")

    def test_identity_is_remembered_across_rounds_but_votes_are_not(self):
        first=self.upload_same();self.confirm(first)
        second=self.upload_same()
        prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options(round=8)).json()
        self.assertTrue(prepared["players"][0]["remembered"])
        self.assertEqual(prepared["players"][0]["selected_id"],1)
        self.assertFalse(any(prepared["remembered_file_corrections"].values()))
        response=self.client.post(f"/api/league-simulator/{second}/calculate",json=self.options(round=8,automatic=True))
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()["results"][0]
        self.assertEqual(result["home"]["players"][0]["vote"],6)
        self.assertEqual(result["home"]["original_total"],66)

    def test_different_file_or_other_owner_does_not_restore_votes(self):
        first=self.upload_same();self.confirm(first)
        from openpyxl import load_workbook
        import io
        book=load_workbook(io.BytesIO(export_bytes()));book.active["A1"]="Another export"
        stream=io.BytesIO();book.save(stream)
        second=self.upload_same(stream.getvalue())
        prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options()).json()
        self.assertFalse(any(prepared["remembered_file_corrections"].values()))
        with TestClient(app) as stranger:
            third=self.upload_same(client=stranger)
            prepared=stranger.post(f"/api/league-simulator/{third}/prepare",json=self.options()).json()
            self.assertFalse(any(prepared["remembered_file_corrections"].values()))

    def test_partial_new_patch_preserves_previous_explicit_vote(self):
        first=self.upload_same();self.confirm(first)
        second=self.upload_same()
        response=self.client.post(f"/api/league-simulator/{second}/calculate",json=self.options(
            automatic=True,corrections={"0-home-0":{"fantasy_vote":6.5,"source_confirmed":True}},
            team_corrections={"0-home":{"total":66.5}}))
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()["results"][0]
        self.assertTrue(result["complete"],result["issues"])
        self.assertEqual((result["home"]["players"][0]["vote"],result["home"]["players"][0]["fantasy_vote"]),(7,6.5))

    def test_ocr_row_signature_prevents_applying_patch_to_changed_row(self):
        first=self.upload_same();self.confirm(first)
        second=self.upload_same()
        with self.engine.begin() as c:
            doc=c.execute(text("SELECT document FROM league_simulations WHERE id=:key"),{"key":second}).scalar_one()
            doc["fixtures"][0]["home"]["players"][0]["name"]="A different goalkeeper"
            import json
            c.execute(text("UPDATE league_simulations SET document=CAST(:doc AS jsonb) WHERE id=:key"),{"key":second,"doc":json.dumps(doc)})
        prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options()).json()
        self.assertNotIn("0-home-0",prepared["remembered_file_corrections"]["corrections"])
        self.assertFalse(prepared["remembered_file_corrections"]["team_corrections"])

    def test_expired_private_import_does_not_restore_corrections(self):
        first=self.upload_same();self.confirm(first)
        with self.engine.begin() as c:
            c.execute(text("UPDATE league_simulations SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second' WHERE id=:key"),{"key":first})
        second=self.upload_same()
        prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options()).json()
        self.assertFalse(any(prepared["remembered_file_corrections"].values()))


    def test_confirmed_truncated_goalkeeper_name_is_reused_on_another_round(self):
        from test_league_simulator import export_with_cells,rating_fixture
        content=export_with_cells({"B6":"Milinkovic-Savic..."})
        candidates,ratings=rating_fixture()
        candidates[0]["player"]="Milinkovic-Savic Vanja"
        candidates[0]["listone_name"]="Milinkovic-Savic V."
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            first=self.upload_same(content);self.confirm(first)
            second=self.upload_same(content)
            prepared=self.client.post(f"/api/league-simulator/{second}/prepare",json=self.options(round=8)).json()
            self.assertTrue(prepared["players"][0]["remembered"])
            self.assertEqual(prepared["players"][0]["selected_id"],1)
            self.assertFalse(any(prepared["remembered_file_corrections"].values()))
