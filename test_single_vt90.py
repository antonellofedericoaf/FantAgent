"""One statistical VT90 across exports, simulator and compatibility aliases."""
import csv
import io
from dataclasses import replace
from openpyxl import load_workbook
from app.analysis.voto_tattica90 import calcola_vt90
from app.services.vt90_policy import single_rating
from app.services.vt90_export_service import Vt90ExportService,standard_row
from app.services.league_simulation_engine import calculate_fixture
from app.web.league_simulator_routes import Calculation
from vt90_algorithm_test import complete
from vt90_integration_test import export_row
from test_league_import_review import fixture_with_bench,RULES


def test_statistical_vote_needs_no_editorial_ratings_and_is_independent_of_them():
    data=complete("DIFENSORE",voto_api_football=None,voto_diretta=None)
    score=calcola_vt90(data).vt90
    assert score is not None
    for api,direct in ((1,10),(10,1),(None,10),(10,None)):
        assert calcola_vt90(replace(data,voto_api_football=api,voto_diretta=direct)).vt90==score


def test_legacy_fields_alias_statistical_score_without_fallback_when_missing():
    assert single_rating({"vt90":6.7,"vt90_calibrated":8})["vt90_calibrated"]==6.7
    assert single_rating({"vt90":None,"vt90_calibrated":8})["vt90_calibrated"] is None
    assert single_rating({"fvt90":9.2,"fvt90_calibrated":10})["fvt90_calibrated"]==9.2


def test_old_export_mode_always_exports_statistical_vote_and_one_column():
    row=export_row(vt90=6.7,vt90_calibrated=8.5)
    assert standard_row(row,"calibrated")[3]==6.7
    wb=load_workbook(io.BytesIO(Vt90ExportService.excel([row],"2026-2027",11,"calibrated")))
    assert wb["Fantacalcio"]["D7"].value==6.7
    headers=[c.value for c in wb["Tattica90"][1]]
    assert headers.count("VT90")==1
    assert not any("calibrat" in str(h).lower() for h in headers)
    csv_headers=next(csv.reader(io.StringIO(Vt90ExportService.csv([row]).decode("utf-8-sig")),delimiter=";"))
    assert csv_headers.count("VT90")==1
    assert not any("calibrat" in h.lower() for h in csv_headers)


def test_old_simulator_vote_selection_resolves_to_single_statistical_vote():
    options=Calculation.model_validate({"season":"2026-2027","round":11,"rules":{"vote_type":"calibrated"}})
    assert options.rules.vote_type=="pure"
    f,assignments,ratings=fixture_with_bench()
    for r in ratings.values():
        r["vt90"]=6
        r["vt90_calibrated"]=9
    result=calculate_fixture(f,ratings,assignments,{**RULES,"vote_type":"calibrated"})
    assert result["complete"],result["issues"]
    assert result["rules"]["vote_type"]=="pure"
    assert result["home"]["simulated_total"]==66
