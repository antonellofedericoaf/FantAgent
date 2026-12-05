"""Name display and cross-provider matching regressions; no network or data writes."""
import unittest
from unittest.mock import MagicMock,patch

from app.normalization.player_names import name_tokens,is_abbreviated,clean_name
from app.services.player_name_service import PlayerNameService
from app.services.league_file_parser import normalize
from app.services.league_player_matcher import suggest,round_catalogue
from app.services.league_automatic_service import match_player


class PlayerNameTests(unittest.TestCase):
    def test_nordic_letters_compare_with_typed_variants_without_changing_display(self):
        for original,typed in [("Åge","Age"),("Østigård","Ostigard"),("Lærke","Laerke"),
                ("Törnqvist","Tornqvist"),("Þórir","Thorir"),("Guðmundsson","Gudmundsson"),
                ("Torbjørn","Torbjorn"),("Karlström","Karlstrom")]:
            with self.subTest(name=original):
                self.assertEqual(normalize(original),normalize(typed))
                self.assertEqual(clean_name(original),original)
        self.assertEqual(normalize("Læ"+"rke"),normalize("LÆRKE"))

    def test_abbreviations_do_not_include_apostrophes_or_dotless_i(self):
        for name in ("M. Koné","Konè M.","L. P. Bouyer"):
            self.assertTrue(is_abbreviated(name))
        for name in ("Nzola M'Bala","Kenan Yıldız","Þórir Jóhann Helgason","Manu Koné"):
            self.assertFalse(is_abbreviated(name))

    def test_verified_names_require_the_exact_provider_id(self):
        self.assertEqual(PlayerNameService.choose("M. Koné",{"id":22147},"22147"),"Manu Koné")
        self.assertEqual(PlayerNameService.choose("E. Lulli",{"id":598615},"598615"),"Emanuele Lulli")
        self.assertEqual(PlayerNameService.choose("E. Lulli",{"id":999},"598615"),"E. Lulli")

    def test_only_compatible_full_profiles_expand_a_short_name(self):
        self.assertEqual(PlayerNameService.choose("M. Frese",{"firstname":"Martin Sønder","lastname":"Frese"}),"Martin Sønder Frese")
        self.assertEqual(PlayerNameService.choose("C. Balentien",{"firstname":"Manuel","lastname":"Valletta"}),"C. Balentien")
        self.assertEqual(PlayerNameService.choose("M. Rossi",{"firstname":"Marco","lastname":"Bianchi"}),"M. Rossi")
        self.assertEqual(PlayerNameService.choose("A. Pirro",{"name":"Pirro"}),"A. Pirro")
        self.assertEqual(PlayerNameService.choose("F. Tomori",{"firstname":"Oluwafikayomi Oluwadamilola","lastname":"Tomori"}),"F. Tomori")

    def test_full_names_restore_verified_glyphs_without_reordering(self):
        self.assertEqual(PlayerNameService.choose("Karlstrom Jesper",{"firstname":"Jesper Kewe","lastname":"Karlström"}),"Karlström Jesper")
        self.assertEqual(PlayerNameService.choose("Tornqvist Noel",{"firstname":"Noel Max Joachim","lastname":"Törnqvist"}),"Törnqvist Noel")
        self.assertEqual(PlayerNameService.choose("Moller Erik",{"firstname":"Erik","lastname":"Hansen"}),"Moller Erik")

    def test_repair_encoding_and_html_entities_without_damaging_nordic_text(self):
        self.assertEqual(clean_name("R. Obri"+chr(196)+chr(135)),"R. Obrić")
        self.assertEqual(clean_name("L. Jovanovi"+chr(196)+chr(135)),"L. Jovanović")
        self.assertEqual(clean_name("Torbj"+chr(195)+chr(184)+"rn"),"Torbjørn")
        self.assertEqual(clean_name("N&apos;Diaye"),"N'Diaye")
        for value in ("Åge","Ødegaard","Ægir","Örn","Þórir","Guðmundsson"):
            self.assertEqual(clean_name(value),value)

    def test_apostrophes_and_dj_spelling_expand_only_the_matching_profile(self):
        for short,profile,expected in [
                ("A. Ndiaye",{"firstname":"Abdoulaye Niakhate","lastname":"N'Diaye"},"Abdoulaye Niakhate N'Diaye"),
                ("K. Ndri",{"firstname":"Konan Ignace Jocelyn","lastname":"N’Dri"},"Konan Ignace Jocelyn N’Dri"),
                ("M. Djuric",{"firstname":"Milan","lastname":"Đurić"},"Milan Đurić")]:
            self.assertEqual(PlayerNameService.choose(short,profile),expected)

    def test_statistics_and_vt90_search_accept_ascii_input(self):
        from app.services.statistics_view_service import StatisticsViewService
        from app.services.vt90_view_service import Vt90ViewService
        from app.services.roster_identity_service import name_key
        rows=[{"player":"Leo Østigård","player_id":1,"rating":7,"vt90":7.1,"round":13}]
        self.assertEqual(StatisticsViewService.select(rows,player_name="Ostigard"),rows)
        store=MagicMock();store.records.return_value=rows
        self.assertEqual(Vt90ViewService(store).select("2026-2027","matches",player="Ostigard"),rows)
        self.assertEqual(name_key("Þórir Helgason"),name_key("Thorir Helgason"))

    def test_baltic_letters_match_ascii_and_keep_correct_display(self):
        for original,typed in [("Jānis Ķirķis","Janis Kirkis"),("Gļebs Žaļims","Glebs Zalims"),
                ("Ģirts Āboliņš","Girts Abolins"),("Žemaitis Ąžuolas","Zemaitis Azuolas"),
                ("Šimkus Žydrūnas","Simkus Zydrunas"),("Ė Ę Į Ų","E E I U"),("Õunapuu Ülev Ööbik Ääre","Ounapuu Ulev Oobik Aare")]:
            with self.subTest(name=original):
                self.assertEqual(normalize(original),normalize(typed))
                self.assertEqual(clean_name(original),original)
        profile={"firstname":"Krišjānis","lastname":"Krūmiņš"}
        self.assertEqual(PlayerNameService.choose("Krumins Krisjanis",profile),"Krūmiņš Krišjānis")

    def test_shared_balkan_letters_restore_verified_spelling(self):
        self.assertEqual(normalize("Modrić"),normalize("Modric"))
        self.assertEqual(PlayerNameService.choose("Modric Luka",{"firstname":"Luka","lastname":"Modrić"}),"Modrić Luka")
        self.assertEqual(PlayerNameService.choose("Djuric Milan",{"firstname":"Milan","lastname":"Đurić"}),"Đurić Milan")

    def test_existing_distinct_diacritics_are_not_silently_overwritten(self):
        self.assertEqual(PlayerNameService.choose("Seid Korać",{"firstname":"Seid","lastname":"Korač"}),"Seid Korać")

    def test_baltic_utf8_mojibake_is_repaired_without_changing_real_angstrom(self):
        original="Šimkus Žydrūnas"
        self.assertEqual(clean_name(original.encode("utf-8").decode("latin1")),original)
        self.assertEqual(clean_name("Åsa Öberg"),"Åsa Öberg")

    def test_transliteration_does_not_confirm_ambiguous_people(self):
        people=[{"player_id":1,"player":"Ole Møller","classic_role":"C"},
                {"player_id":2,"player":"Ole Moller","classic_role":"C"}]
        self.assertIsNone(suggest({"name":"Ole Moller","role":"C"},people)[0])


class CatalogueIdentityTests(unittest.TestCase):
    def test_listone_and_old_full_name_ids_use_one_rated_identity_and_fantasy_role(self):
        quotes=[{"player_id":101,"player":"Kone Manu","listone_name":"Konè M.","classic_role":"c","team_code":"ROM"},
                {"player_id":102,"player":"Lulli Emanuele","listone_name":"Lulli","classic_role":"d","team_code":"ROM"}]
        providers=[{"player_id":101,"source":"fantacalcio","external_id":"5589"},
                   {"player_id":102,"source":"fantacalcio","external_id":"7599"},
                   {"player_id":201,"source":"api_football","external_id":"22147"},
                   {"player_id":202,"source":"api_football","external_id":"598615"},
                   {"player_id":301,"source":"sofascore","external_id":"974087"},
                   {"player_id":302,"source":"sofascore","external_id":"1955992"}]
        records=[{"player_id":201,"player":"M. Koné","match_id":99,"round":13,"classic_role":"C","vt90":7.3,"vt90_calibrated":7.3},
                 {"player_id":202,"player":"E. Lulli","match_id":99,"round":13,"classic_role":"C","vt90":7.6,"vt90_calibrated":7.5}]
        names=[(101,"Kone Manu"),(102,"Lulli Emanuele"),(201,"M. Koné"),(202,"E. Lulli"),
               (301,"Manu Koné"),(302,"Emanuele Lulli")]
        results=[]
        for values in (quotes,[],providers,names,[],[(99,"finished")]):
            result=MagicMock()
            result.mappings.return_value.all.return_value=values
            result.all.return_value=values
            results.append(result)
        connection=MagicMock()
        connection.execute.side_effect=results
        mocked=MagicMock();mocked.connect.return_value.__enter__.return_value=connection
        with patch("app.services.league_player_matcher.engine",mocked),\
             patch("app.services.league_player_matcher.Vt90ViewService") as view:
            view.return_value.select.return_value=records
            candidates,ratings=round_catalogue("2026-2027",13)
        self.assertEqual({c["player_id"] for c in candidates},{201,202})
        self.assertEqual(ratings[202]["classic_role"],"D")
        self.assertEqual(ratings[202]["vt90_calibrated"],7.5)
        for raw,expected,old_ids in [({"name":"Konè M.","role":"C","club_code":"ROM"},201,[101,301]),
                                    ({"name":"Lulli","role":"D","club_code":"ROM"},202,[102,302])]:
            self.assertEqual(suggest(raw,candidates)[0],expected)
            source=(normalize(raw["name"]),raw["role"],raw["club_code"])
            for old in old_ids:
                self.assertEqual(match_player(raw,candidates,{source:old}),(expected,[],True))
        self.assertEqual(next(c for c in candidates if c["player_id"]==201)["player"],"Manu Koné")


if __name__=="__main__":
    unittest.main()
