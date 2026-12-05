"""Classico substitution policies and office reserves: deterministic fixtures."""
import unittest
from app.services.league_substitution_service import resolve_lineup
from app.services.league_simulation_engine import calculate_fixture
from app.web.league_simulator_routes import Rules
from test_league_simulator import SimulatorDatabaseCase,export_bytes
from openpyxl import load_workbook
import io


def team(formation="4-4-2",missing=(),bench=()):
    roles=["P"]+["D"]*int(formation[0])+["C"]*int(formation[2])+["A"]*int(formation[4])
    players=[]
    for i,role in enumerate(roles):
        players.append({"key":"p"+str(i),"name":"Player "+str(i),"role":role,"bench":False,
            "vote":None if i in missing else 6,"fantasy_vote":None if i in missing else 6})
    for i,(role,vote) in enumerate(bench):
        players.append({"key":"b"+str(i),"name":"Bench "+str(i),"role":role,"bench":True,
            "vote":vote,"fantasy_vote":vote})
    return {"name":"Team","formation":formation,"players":players,"total":None}


def comparison(home,mutate_ratings=None,**options):
    away=team()
    away["players"]=[{**p,"key":"away-"+p["key"]} for p in away["players"]]
    all_players=home["players"]+away["players"]
    assignments={p["key"]:i+1 for i,p in enumerate(all_players)}
    ratings={assignments[p["key"]]:{"player":p["name"],"classic_role":p["role"],"vt90":6.5,
        "vt90_calibrated":6.5,"provisional":False} for p in all_players}
    if mutate_ratings:
        mutate_ratings(ratings)
    result=calculate_fixture({"home":home,"away":away,"original_score":None},ratings,assignments,
        Rules(**options).model_dump())
    return result


class SubstitutionTests(unittest.TestCase):
    def test_short_team_is_always_calculated_in_ten_or_nine_without_confirmation(self):
        for missing,expected in [((0,),10),((0,1),9)]:
            result=comparison(team(missing=missing,bench=[("A",6)]),allow_short_teams=False)
            self.assertTrue(result["complete"],result["issues"])
            self.assertEqual(len(result["home"]["players"]),expected)
            self.assertEqual(result["home"]["simulated_total"],6.5*expected)
            self.assertEqual(result["home"]["real_player_count"],expected)

    def test_hybrid_prefers_same_role_dynamic_prefers_bench_order(self):
        source=team(missing=(5,),bench=[("A",6),("C",6)])
        hybrid=resolve_lineup(source,substitution_mode="hybrid")
        dynamic=resolve_lineup(source,substitution_mode="dynamic")
        self.assertEqual((hybrid["substitutions"][0]["in"],hybrid["formation"]),("Bench 1","4-4-2"))
        self.assertEqual((dynamic["substitutions"][0]["in"],dynamic["formation"]),("Bench 0","4-3-3"))
        source["players"][-1].update(vote=None,fantasy_vote=None)
        self.assertEqual(resolve_lineup(source,substitution_mode="hybrid")["formation"],"4-3-3")

    def test_invalid_module_is_never_used_and_keeper_requires_keeper(self):
        source=team("3-4-3",missing=(4,),bench=[("A",6)])
        result=resolve_lineup(source,substitution_mode="dynamic")
        self.assertEqual(len(result["players"]),10)
        self.assertEqual(result["substitutions"],[])
        source=team(missing=(0,),bench=[("D",6),("C",6),("A",6)])
        for mode in ["traditional","hybrid","dynamic"]:
            self.assertEqual(len(resolve_lineup(source,substitution_mode=mode)["players"]),10)

    def test_maximum_changes_follows_bench_order_and_sv_reserves_do_not_count(self):
        source=team(missing=(1,5),bench=[("A",6),("C",6),("D",6)])
        result=resolve_lineup(source,max_substitutions=1)
        self.assertEqual(result["substitutions"][0]["in"],"Bench 1")
        self.assertEqual(len(result["players"]),10)
        source=team(missing=(10,),bench=[("A",None),("A",6)])
        result=resolve_lineup(source,max_substitutions=1)
        self.assertEqual(result["substitutions"][0]["in"],"Bench 1")
        self.assertEqual(len(result["players"]),11)

    def test_allowed_modules_limit_the_dynamic_changes(self):
        source=team(missing=(5,),bench=[("A",6),("C",6)])
        result=resolve_lineup(source,substitution_mode="dynamic",allowed_formations=["4-4-2"])
        self.assertEqual(result["substitutions"][0]["in"],"Bench 1")
        self.assertEqual(result["formation"],"4-4-2")

    def test_office_goalkeeper_is_political_not_a_fabricated_vt90(self):
        result=comparison(team(missing=(0,)),office_reserve_mode="standard",office_goalkeeper_vote=2.5)
        self.assertTrue(result["complete"],result["issues"])
        home=result["home"]
        reserve=next(p for p in home["players"] if p.get("office_reserve"))
        self.assertIsNone(reserve["vt90"])
        self.assertEqual(reserve["simulated_fantasy"],2.5)
        self.assertEqual(home["simulated_total"],67.5)
        self.assertEqual((home["real_player_count"],home["scoring_count"],home["office_reserve_count"]),(10,11,1))

    def test_office_modes_respect_substitution_budget_and_extra_exception(self):
        source=team(missing=(0,1,10),bench=[("A",6)])
        for mode,office,scoring in [("off",0,9),("standard",0,9),("unique",0,9),
                                    ("unique_extra",1,10),("unlimited",2,11)]:
            result=resolve_lineup(source,max_substitutions=1,office_reserve_mode=mode)
            self.assertEqual((result["office_reserve_count"],result["scoring_count"]),(office,scoring),mode)
        result=resolve_lineup(source,max_substitutions=3,office_reserve_mode="unique")
        self.assertEqual(result["office_reserve_count"],1)

    def test_office_outfield_value_and_original_totals_are_checked(self):
        home=team(missing=(1,),bench=[])
        result=comparison(home,office_reserve_mode="unique_extra",office_outfield_vote=4.5)
        self.assertTrue(result["complete"])
        self.assertEqual(result["home"]["simulated_total"],69.5)
        self.assertEqual(result["home"]["original_total"],64.5)
        home["total"]=60
        result=comparison(home,office_reserve_mode="unique_extra",office_outfield_vote=4.5)
        self.assertFalse(result["complete"])
        self.assertTrue(any("Totale originale" in issue for issue in result["issues"]))

    def test_unknown_ocr_presence_is_not_a_free_office_reserve(self):
        source=team(missing=(0,))
        source["players"][0]["appearance"]="unknown"
        result=resolve_lineup(source,office_reserve_mode="unlimited")
        self.assertEqual(result["office_reserve_count"],0)
        self.assertTrue(any("Presenza" in issue for issue in result["issues"]))
        source["players"][0].update(appearance="sv",role=None)
        result=resolve_lineup(source,office_reserve_mode="unlimited")
        self.assertEqual(result["office_reserve_count"],0)
        self.assertTrue(any("Ruolo" in issue for issue in result["issues"]))

    def test_missing_vt90_does_not_trigger_substitution_or_office(self):
        source=team(bench=[("P",6)])
        result=comparison(source,office_reserve_mode="unlimited",
            mutate_ratings=lambda rows:rows[1].update(vt90=None,vt90_calibrated=None))
        self.assertFalse(result["complete"])
        self.assertTrue(any("VT90 non disponibile" in issue for issue in result["issues"]))
        self.assertEqual(result["home"]["office_reserve_count"],0)
        self.assertEqual(result["home"]["substitutions"],[])


class SubstitutionApiTests(SimulatorDatabaseCase):
    def upload_short(self):
        book=load_workbook(io.BytesIO(export_bytes()))
        for column in [5,6]:book.active.cell(6,column).value=None
        book.active.cell(4,6).value=60
        book.active.cell(2,17).value="0-1"
        stream=io.BytesIO();book.save(stream)
        response=self.client.post("/api/league-simulator/upload?filename=short.xlsx",content=stream.getvalue())
        self.assertEqual(response.status_code,201,response.text)
        return response.json()["id"]

    def test_short_side_can_download_without_the_old_checkbox(self):
        key=self.upload_short()
        body=self.options(automatic=True,rules={"allow_short_teams":False})
        response=self.client.post(f"/api/league-simulator/{key}/calculate",json=body)
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["scoring_count"],10)
        png=self.client.post(f"/api/league-simulator/{key}/card",json={**body,"snapshot_token":report["snapshot_token"]})
        self.assertEqual(png.status_code,200)

    def test_rule_validation_and_fingerprint_bind_office_and_module_settings(self):
        key=self.upload()
        for rules in [{"max_substitutions":12},{"office_goalkeeper_vote":11},{"office_reserve_mode":"invalid"},
                      {"substitution_mode":"invalid"},{"allowed_formations":[]}]:
            self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,rules=rules)).status_code,422)
        body=self.options(automatic=True)
        report=self.client.post(f"/api/league-simulator/{key}/calculate",json=body).json()["results"][0]
        changed={**body,"rules":{"office_reserve_mode":"unlimited"},"snapshot_token":report["snapshot_token"]}
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/card",json=changed).status_code,409)


if __name__=="__main__":
    unittest.main()
