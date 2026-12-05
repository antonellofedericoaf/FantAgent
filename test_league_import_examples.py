"""Optional regressions against the user's two original screenshots and matching XLSX."""
from pathlib import Path
import shutil
import unittest
from app.services.league_file_parser import parse_league_file,normalize
from app.services.league_screenshot_ocr import parse_screenshot,read_image,ocr_slot

EXAMPLES=Path(__file__).resolve().parent.parent/"esempi"
SAMPLES=[("WhatsApp Image 2026-12-02 at 10.51.57.jpeg",2),
         ("WhatsApp Image 2026-12-02 at 11.00.21.jpeg",4)]
BOOK=EXAMPLES/"astapiazza-2026-2027_formazioni_784052_g9.xlsx"


@unittest.skipUnless(shutil.which("tesseract") and BOOK.exists()
                     and all((EXAMPLES/name).exists() for name,_ in SAMPLES),
                     "Original local examples and Tesseract required")
class OriginalScreenshotRegressionTests(unittest.TestCase):
    def test_all_imported_names_roles_benches_and_votes_match_excel(self):
        workbook=parse_league_file(BOOK.read_bytes(),BOOK.name)
        for name,index in SAMPLES:
            with ocr_slot():
                image=read_image((EXAMPLES/name).read_bytes())
                try:document=parse_screenshot(image)
                finally:image.close()
            actual=document["fixtures"][0]
            expected=workbook["fixtures"][index]
            self.assertEqual(actual["original_score"],expected["original_score"])
            for side in ["home","away"]:
                self.assertEqual(actual[side]["formation"],expected[side]["formation"])
                self.assertEqual(actual[side]["total"],expected[side]["total"])
                self.assertEqual(len(actual[side]["players"]),len(expected[side]["players"]))
                for row,source in zip(actual[side]["players"],expected[side]["players"]):
                    with self.subTest(file=name,side=side,player=source["name"]):
                        self.assertEqual(normalize(row["name"]),normalize(source["name"]))
                        for field in ["role","bench","vote","fantasy_vote"]:
                            self.assertEqual(row[field],source[field])
                        self.assertEqual(row["appearance"],"played" if source["vote"] is not None else "sv")


    @unittest.skipUnless((EXAMPLES/"WhatsApp Image 2026-12-02 at 12.49.36.jpeg").exists(),
                         "Third original screenshot required")
    def test_mota_sv_maldini_and_truncated_goalkeeper_badges(self):
        with ocr_slot():
            image=read_image((EXAMPLES/"WhatsApp Image 2026-12-02 at 12.49.36.jpeg").read_bytes())
            try:document=parse_screenshot(image)
            finally:image.close()
        fixture=document["fixtures"][0]
        self.assertEqual(len([p for p in fixture["home"]["players"] if not p["bench"]]),11)
        players={p["name"]:p for p in fixture["home"]["players"]}
        self.assertFalse(players["Mota"]["bench"])
        self.assertEqual(players["Mota"]["appearance"],"sv")
        self.assertTrue(players["Maldini"]["bench"])
        self.assertEqual((players["Maldini"]["vote"],players["Maldini"]["fantasy_vote"]),(7,10))
        self.assertEqual((players["Milinkovic-Savic..."]["vote"],
                          players["Milinkovic-Savic..."]["fantasy_vote"]),(7,6))
        from app.services.league_substitution_service import resolve_lineup
        lineup=resolve_lineup(fixture["home"])
        self.assertTrue(any(s["out"]=="Mota" and s["in"]=="Maldini" for s in lineup["substitutions"]))
