"""End-to-end Mantra and modifier calculations in the isolated simulator database."""
import csv
import io
from unittest.mock import patch
from openpyxl import load_workbook
from test_league_simulator import SimulatorDatabaseCase,export_bytes,rating_fixture
from app.services.league_mantra_service import FORMATIONS,classic_role
from app.services.league_file_parser import parse_league_file
from test_league_mantra_modifiers import band_config


def mantra_export(module="4-3-3"):
    book=load_workbook(io.BytesIO(export_bytes()))
    sheet=book.active
    sheet["B4"]=sheet["S4"]=module
    candidates,ratings=rating_fixture()
    for side,offset in enumerate((0,17)):
        for i,role in enumerate(FORMATIONS[module]):
            sheet.cell(6+i,offset+1,role)
            pid=side*11+i+1
            candidate=next(c for c in candidates if c["player_id"]==pid)
            candidate["classic_role"]=classic_role(role)
            candidate["mantra_roles"]=role
    sheet["A18"]=sheet["R18"]="A/PC"
    stream=io.BytesIO();book.save(stream);book.close()
    return stream.getvalue(),candidates,ratings


class MantraApiTests(SimulatorDatabaseCase):
    def upload_mantra(self):
        content,candidates,ratings=mantra_export()
        response=self.client.post("/api/league-simulator/upload?filename=mantra.xlsx",content=content)
        self.assertEqual(response.status_code,201,response.text)
        self.assertEqual(response.json()["game_hint"],"mantra")
        return response.json()["id"],candidates,ratings

    def test_native_mantra_xlsx_prepare_calculate_and_card(self):
        key,candidates,ratings=self.upload_mantra()
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            options=self.options(game_mode="mantra",automatic=True)
            prepared=self.client.post(f"/api/league-simulator/{key}/prepare",json={k:v for k,v in options.items() if k!="automatic"})
            self.assertEqual(prepared.status_code,200,prepared.text)
            self.assertTrue(prepared.json()["candidates"][0]["mantra_roles"])
            response=self.client.post(f"/api/league-simulator/{key}/calculate",json=options)
            self.assertEqual(response.status_code,200,response.text)
            result=response.json()["results"][0]
            self.assertTrue(result["complete"],result["issues"])
            self.assertEqual(result["doubts"],[])
            self.assertTrue(all(p["mantra_position"] for p in result["home"]["players"]))
            card=self.client.post(f"/api/league-simulator/{key}/card",
                                  json={**options,"snapshot_token":result["snapshot_token"]})
            self.assertEqual(card.status_code,200,card.text if card.status_code!=200 else "")

    def test_mantra_file_cannot_silently_run_as_classic(self):
        key,_,_=self.upload_mantra()
        response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(automatic=True))
        self.assertEqual(response.status_code,422)

    def test_d_factor_validates_original_total_after_bonus(self):
        key,candidates,ratings=self.upload_mantra()
        options=self.options(game_mode="mantra",automatic=True,
                             rules={"modifiers":{"d_factor":band_config()}},
                             team_corrections={"0-home":{"total":67},"0-away":{"total":67}})
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            response=self.client.post(f"/api/league-simulator/{key}/calculate",json=options)
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()["results"][0]
        self.assertTrue(result["complete"],result["issues"])
        self.assertEqual(result["home"]["original_modifier_total"],1)
        self.assertEqual(result["home"]["simulated_modifier_total"],3)

    def test_multirole_csv_keeps_mantra_roles(self):
        content,_,_=mantra_export("4-2-3-1")
        book=load_workbook(io.BytesIO(content),data_only=True)
        stream=io.StringIO();csv.writer(stream,delimiter=";").writerows(book.active.values);book.close()
        doc=parse_league_file(stream.getvalue().encode(),"mantra.csv")
        self.assertEqual(doc["game_hint"],"mantra")
        self.assertEqual(doc["fixtures"][0]["home"]["formation"],"4-2-3-1")
        self.assertEqual(doc["fixtures"][0]["home"]["players"][7]["mantra_roles"],"T/W")
