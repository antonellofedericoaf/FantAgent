"""User anchors, keeper fairness, growth headroom and display names."""
import unittest
from app.services.t90_quotation_service import draft_price
from app.services.t90_competition_data_service import full_name


class PriceScaleTests(unittest.TestCase):
    def test_current_haaland_anchor_and_structural_growth_room(self):
        self.assertEqual(draft_price("A",8.775,7.983333333,.992063492,1),42)
        future=draft_price("A",11,10,1,1)
        self.assertGreater(future,44)
        self.assertLessEqual(future,60)
        self.assertEqual(draft_price("A",100,100,1,1),60)

    def test_regular_keeper_no_longer_uses_outfield_fantasy_scale(self):
        self.assertGreaterEqual(draft_price("P",6.4,6.4,1,1,.3),12)
        self.assertGreater(draft_price("P",7.5,7.5,1,1,.5),draft_price("P",5.5,5.5,1,1,0))
        self.assertEqual(draft_price("P",6.5,6.5,0,0,.4),1)

    def test_outfield_order_and_uniform_initial_rescaling(self):
        self.assertLess(draft_price("A",6,6,.3,.3),draft_price("A",7,7,.8,.8))
        self.assertLess(draft_price("D",7,7,1,1),draft_price("C",7,7,1,1))
        self.assertLessEqual(draft_price("C",7.5,7.5,1,1),30)

    def test_short_name_drops_middle_names_preserves_family_particles(self):
        self.assertEqual(full_name({"firstname":"Erling","lastname":"Braut Haaland","name":"E. Haaland"}),"Erling Haaland")
        self.assertEqual(full_name({"firstname":"Alisson Ramsés","lastname":"Becker","name":"Alisson Becker"}),"Alisson Becker")
        self.assertEqual(full_name({"firstname":"Dominic Nathaniel","lastname":"Calvert-Lewin","name":"D. Calvert-Lewin"}),"Dominic Calvert-Lewin")
        self.assertEqual(full_name({"firstname":"Alex","lastname":"de Bruyne","name":"A. de Bruyne"}),"Alex de Bruyne")
        self.assertEqual(full_name({"name":"Known Nickname"}),"Known Nickname")
