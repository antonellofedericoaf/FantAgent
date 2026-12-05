"""OCR drafts, explicit bonus confirmation and ownership use isolated PostgreSQL schemas."""
import copy
import io
import shutil
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.services.auth_service import AuthService
from app.services.league_file_parser import parse_league_file
from app.services.league_screenshot_ocr import read_image,parse_screenshot,ocr_slot,_vote
from test_league_simulator import SimulatorDatabaseCase,export_bytes,rating_fixture,NAMES


def screenshot_bytes(dual=False):
    image=Image.new("RGB",(600,1100),"white");draw=ImageDraw.Draw(image)
    def text(x,y,value,size=19,color="#102234"):
        try:font=ImageFont.truetype("DejaVuSans.ttf",size)
        except OSError:font=ImageFont.load_default(size=size)
        draw.text((x,y),value,font=font,fill=color)
    text(70,28,"Casa test");text(390,28,"Ospite test");text(272,24,"1-1",23,"#258cc9")
    text(70,61,"3-4-3",16);text(449,61,"3-4-3",16);text(259,65,"66",18);text(322,65,"66",18)
    roles=["P"]+["D"]*3+["C"]*4+["A"]*3
    colors={"P":"#ffb000","D":"#59c31e","C":"#087aff","A":"#f51f4f"}
    for index,role in enumerate(roles+["A"]):
        y=130+index*51 if index<11 else 795
        for side,cx in [(0,39),(1,561)]:
            draw.ellipse((cx-12,y-12,cx+12,y+12),fill=colors[role]);text(cx-6,y-10,role,15,"white")
            name=NAMES[side*11+index] if index<11 else ["Riserveuno","Riservedue"][side]
            if side==0:text(62,y-11,name)
            else:
                try:font=ImageFont.truetype("DejaVuSans.ttf",19)
                except OSError:font=ImageFont.load_default(size=19)
                text(538-draw.textlength(name,font=font),y-11,name)
            if dual:
                text(253 if side==0 else 313,y-18,"5.5",16,"#777777")
                text(264 if side==0 else 324,y+4,"6",16,"#1870ac")
            else:
                text(264 if side==0 else 324,y-11,"6",19,"#1870ac")
    text(250,730,"Panchina",20)
    stream=io.BytesIO();image.save(stream,format="PNG");return stream.getvalue()


def draft_document():
    doc=parse_league_file(export_bytes(),"test.xlsx")
    doc["format"]="image_ocr";doc["ocr"]={"reviewed":False,"revision":0,"warnings":["Controlla i dati letti."]}
    for side in ["home","away"]:
        for p in doc["fixtures"][0][side]["players"]:
            pid=int(p["name"].split()[-1]);p["name"]=NAMES[pid-1] if pid<=22 else ["Riserveuno","Riservedue"][pid-23]
            p["appearance"]="played";p["vote"]=None;p["confirmed_bonus"]=None
    return doc


def image_ratings():
    rows,ratings=rating_fixture()
    for pid,row in ratings.items():
        row["player"]=NAMES[pid-1] if pid<=22 else ["Riserveuno","Riservedue"][pid-23]
        row["listone_name"]=row["player"];row["fvt90"]=row["vt90"]
    return rows,ratings


def review_body(payload,confirmed=False,bonus=None):
    fixture=payload["fixture"]
    result={"revision":payload["ocr"]["revision"],"confirmed":confirmed,"season":"2026-2027","round":7,
            "max_substitutions":3,"original_score":fixture["original_score"]}
    for side in ["home","away"]:
        team=fixture[side]
        result[side]={k:team[k] for k in ["name","formation","total"]}
        result[side]["players"]=[{k:p.get(k) for k in ["name","role","bench","appearance","vote","fantasy_vote","confirmed_bonus"]}
                                for p in team["players"]]
        for p in result[side]["players"]:
            if bonus is not None:p["vote"]=None;p["confirmed_bonus"]=bonus
    return result


class LocalOcrTests(unittest.TestCase):
    def test_image_validation_and_missing_decimal_never_guessed(self):
        for data in [b"not an image",b"",b"x"*(4*1024*1024+1)]:
            with self.assertRaises(ValueError):read_image(data)
        stream=io.BytesIO();Image.new("RGB",(600,300)).save(stream,format="PNG")
        with self.assertRaises(ValueError):read_image(stream.getvalue())
        self.assertEqual(_vote("75"),(None,"unknown"))
        self.assertEqual(_vote("7.5"),(7.5,"played"))
        self.assertEqual(_vote("SV"),(None,"sv"))

    def test_no_engine_and_concurrency_limit_fail_cleanly(self):
        with patch("app.services.league_screenshot_ocr.shutil.which",return_value=None):
            with self.assertRaises(HTTPException) as error:
                with ocr_slot():pass
            self.assertEqual(error.exception.status_code,503)
        with patch("app.services.league_screenshot_ocr.shutil.which",return_value="/fake/tesseract"):
            with ocr_slot(),ocr_slot():
                with self.assertRaises(HTTPException) as error:
                    with ocr_slot():pass
                self.assertEqual(error.exception.status_code,429)

    @unittest.skipUnless(shutil.which("tesseract"),"Local OCR engine is not installed")
    def test_native_ocr_reads_two_teams_without_fabricating_base_votes(self):
        with ocr_slot():doc=parse_screenshot(read_image(screenshot_bytes()))
        fixture=doc["fixtures"][0]
        self.assertEqual(fixture["original_score"],[1,1])
        self.assertEqual([fixture[s]["total"] for s in ["home","away"]],[66,66])
        for side in ["home","away"]:
            self.assertEqual(len([p for p in fixture[side]["players"] if not p["bench"]]),11)
            self.assertEqual(fixture[side]["formation"],"3-4-3")
            self.assertTrue(all(p["vote"] is None for p in fixture[side]["players"]))
        self.assertFalse(doc["ocr"]["reviewed"])

    @unittest.skipUnless(shutil.which("tesseract"),"Local OCR engine is not installed")
    def test_native_stacked_votes_are_kept_distinct(self):
        with ocr_slot():doc=parse_screenshot(read_image(screenshot_bytes(dual=True)))
        self.assertEqual(doc["ocr"]["display"],"vote_and_fantasy")
        for side in ["home","away"]:
            first=doc["fixtures"][0][side]["players"][0]
            self.assertEqual(first["vote"],5.5)
            self.assertEqual(first["fantasy_vote"],6)


    @unittest.skipUnless(shutil.which("tesseract"),"Local OCR engine is not installed")
    def test_numeric_disagreement_requires_manual_value(self):
        from app.services.league_screenshot_ocr import _numeric_columns
        def conflicting(*args):
            result=_numeric_columns(*args)
            for token in result["home"]:
                if token["text"]=="6":
                    token["text"]="8"
                    break
            return result
        with ocr_slot(),patch("app.services.league_screenshot_ocr._numeric_columns",side_effect=conflicting):
            doc=parse_screenshot(read_image(screenshot_bytes()))
        first=doc["fixtures"][0]["home"]["players"][0]
        self.assertEqual(first["appearance"],"unknown")
        self.assertIsNone(first["fantasy_vote"])



class ScreenshotApiTests(SimulatorDatabaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stack.enter_context(patch("app.services.league_screenshot_ocr.ocr_slot",side_effect=lambda:nullcontext()))
        cls.stack.enter_context(patch("app.services.league_screenshot_ocr.parse_screenshot",side_effect=lambda image:copy.deepcopy(draft_document())))
        cls.stack.enter_context(patch("app.services.league_simulation_service.round_catalogue",side_effect=lambda *args:image_ratings()))
        cls.stack.enter_context(patch("app.services.league_screenshot_review.round_catalogue",side_effect=lambda *args:image_ratings()))

    def image_upload(self):
        r=self.client.post("/api/league-simulator/upload?filename=screenshot.png",content=screenshot_bytes())
        self.assertEqual(r.status_code,201,r.text)
        return r.json()["id"],r.json()["image_review"]

    def test_review_required_and_missing_bonus_does_not_become_zero(self):
        key,payload=self.image_upload()
        self.assertFalse(payload["ocr"]["reviewed"])
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options()).status_code,409)
        r=self.client.post(f"/api/league-simulator/{key}/image-review",json=review_body(payload,True))
        self.assertEqual(r.status_code,422)
        self.assertIn("voto base o il bonus",r.text)
        r=self.client.post(f"/api/league-simulator/{key}/image-review",json=review_body(payload,True,0))
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["fixture"]["home"]["players"][0]["vote"],6)
        result=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options())
        self.assertTrue(result.json()["results"][0]["complete"])
        self.assertTrue(result.json()["results"][0]["screenshot_reviewed"])
        self.assertEqual(result.json()["results"][0]["input_format"],"image_ocr")

    def test_bonus_proposals_are_optional_and_not_applied_silently(self):
        key,payload=self.image_upload()
        prepared=self.client.post(f"/api/league-simulator/{key}/prepare",json=self.options()).json()
        assignments={p["key"]:p["selected_id"] for p in prepared["players"]}
        hints=self.client.post(f"/api/league-simulator/{key}/bonus-hints",json=self.options(assignments=assignments))
        self.assertEqual(hints.status_code,200,hints.text)
        self.assertEqual(hints.json()["proposals"]["0-home-0"]["bonus"],0)
        stored=self.client.get(f"/api/league-simulator/{key}/image-review").json()
        self.assertIsNone(stored["fixture"]["home"]["players"][0]["vote"])
        self.assertFalse(stored["ocr"]["reviewed"])

    def test_revision_conflict_and_editing_invalidates_old_snapshots(self):
        key,payload=self.image_upload()
        body=review_body(payload,True,0)
        saved=self.client.post(f"/api/league-simulator/{key}/image-review",json=body)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/image-review",json=body).status_code,409)
        result=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options()).json()["results"][0]
        changed=review_body(saved.json(),False,0);changed["home"]["name"]="Correzione OCR"
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/image-review",json=changed).status_code,200)
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/card",json=self.options(snapshot_token=result["snapshot_token"])).status_code,409)
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options()).status_code,409)

    def test_unknown_status_and_role_counts_need_correction(self):
        key,payload=self.image_upload()
        body=review_body(payload,True,0);body["home"]["players"][0]["appearance"]="unknown"
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/image-review",json=body).status_code,422)
        body["home"]["players"][0]["appearance"]="played";body["home"]["players"][0]["role"]="D"
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/image-review",json=body).status_code,422)

    def test_confirmation_is_bound_to_chosen_season_and_round(self):
        key,payload=self.image_upload()
        self.client.post(f"/api/league-simulator/{key}/image-review",json=review_body(payload,True,0))
        r=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(round=8))
        self.assertEqual(r.status_code,409)
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options()).status_code,200)

    def test_source_corrections_and_sv_do_not_invent_a_base_vote(self):
        key,payload=self.image_upload()
        body=review_body(payload,True,0)
        body["home"]["players"][0].update(fantasy_vote=7,vote=6,confirmed_bonus=None)
        body["home"]["total"]=67
        body["away"]["players"][-1].update(appearance="sv",vote=None,fantasy_vote=None,confirmed_bonus=None)
        saved=self.client.post(f"/api/league-simulator/{key}/image-review",json=body)
        self.assertEqual(saved.status_code,200,saved.text)
        team=saved.json()["fixture"]["home"]
        self.assertEqual(team["players"][0]["confirmed_bonus"],1)
        self.assertIsNone(saved.json()["fixture"]["away"]["players"][-1]["vote"])

    def test_ownership_guest_and_shared_browser_accounts(self):
        key,payload=self.image_upload()
        other=TestClient(self.client.app);self.addCleanup(other.close)
        for endpoint in ["image-review","bonus-hints"]:
            response=other.post(f"/api/league-simulator/{key}/{endpoint}",
                                json=review_body(payload) if endpoint=="image-review" else self.options())
            self.assertEqual(response.status_code,404)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        key,payload=self.image_upload()
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(503))
        self.assertEqual(self.client.get(f"/api/league-simulator/{key}/image-review").status_code,404)
        self.client.cookies.delete(AuthService.COOKIE_NAME)
        self.assertEqual(self.client.get(f"/api/league-simulator/{key}/image-review").status_code,404)

    def test_image_upload_and_review_for_each_role_and_suspended_session(self):
        for uid,expected in [(None,201),(501,201),(503,201),(502,201),(504,403)]:
            with self.subTest(user_id=uid):
                self.client.cookies.clear()
                if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
                response=self.client.post("/api/league-simulator/upload?filename=screenshot.png",content=screenshot_bytes())
                self.assertEqual(response.status_code,expected,response.text)
                if expected==201:
                    key=response.json()["id"]
                    review=review_body(response.json()["image_review"],True,0)
                    saved=self.client.post(f"/api/league-simulator/{key}/image-review",json=review)
                    self.assertEqual(saved.status_code,200,saved.text)

    def test_review_cannot_change_an_excel_import_and_invalid_images_rejected(self):
        key=self.upload()
        fake={"fixture":draft_document()["fixtures"][0],"ocr":{"revision":0}}
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/image-review",json=review_body(fake)).status_code,409)
        response=self.client.post("/api/league-simulator/upload?filename=bad.jpeg",content=b"invalid")
        self.assertEqual(response.status_code,422)


if __name__=="__main__":unittest.main()
