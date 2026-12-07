"""Regression: benchmark rows must follow reviewed identities, without fuzzy joins or double votes."""
import unittest
from unittest.mock import MagicMock, patch
from app.services.t90_serie_a_quotation_source import T90SerieAQuotationSource, canonical_player_id


class QuotationIdentityTests(unittest.TestCase):
    def test_adapter_reads_linked_profile_and_votes_without_double_counting(self):
        quote={"external_player_id":6052,"player_id":41,"player_name":"Hojlund",
            "local_name":"Hojlund Rasmus","local_team":"Napoli","team_slug":"Napoli","team_code":"NAP",
            "classic_role":"A","classic_current":22,"classic_initial":28,"captured_at":"2026-12-07"}
        records=[
            {"kind":"team","external_team_id":492,"payload":{"team":{"id":492,"name":"Napoli"}}},
            {"kind":"fixture","local_match_id":77,"external_fixture_id":100,"payload":{}},
            {"kind":"player_profile","local_player_id":1603,"payload":{"id":288006,
                "firstname":"Rasmus Winther","lastname":"Højlund","name":"R. Højlund"}},
        ]
        connection=MagicMock()
        connection.execute.return_value.mappings.side_effect=[[quote],records]
        engine=MagicMock()
        engine.connect.return_value.__enter__.return_value=connection
        source=T90SerieAQuotationSource("2026-2027",engine)
        base={"match_id":77,"api_team_id":492,"minutes":90,"vt90":8,"fvt90":11,"inputs":{}}
        votes=[{**base,"player_id":41,"coverage":.3},{**base,"player_id":1603,"coverage":.9},
               {**base,"player_id":999,"coverage":1}]
        with patch("app.services.t90_serie_a_quotation_source.quotation_identity_links",return_value={41:1603}), \
             patch("app.services.vt90_service.Vt90Service.records",return_value=votes):
            data=source.data()
            result=source.ratings(data)
        self.assertEqual(source.reference[6052]["local_player_id"],1603)
        self.assertEqual(data["squad_player"][0]["payload"]["name"],"Rasmus Højlund")
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]["player_id"],result[0]["minutes"],result[0]["fantasy_vote"]),(6052,90,11))
        self.assertEqual(result[0]["coverage"],.9)
        self.assertTrue(all(str(call.args[0]).lstrip().startswith("SELECT") for call in connection.execute.call_args_list))

    def test_established_single_name_stays_searchable(self):
        from app.services.t90_competition_data_service import full_name
        self.assertEqual(full_name({"firstname":"Gleison","lastname":"Silva Nascimento","name":"Bremer"}),"Bremer")
        self.assertEqual(full_name({"firstname":"Domilson","lastname":"Cordeiro dos Santos","name":"Dodô"}),"Dodô")

    def test_identity_chains_are_resolved_and_cycles_fail(self):
        self.assertEqual(canonical_player_id(41,{41:100,100:1603}),1603)
        self.assertEqual(canonical_player_id(999,{41:1603}),999)
        self.assertIsNone(canonical_player_id(None,{41:1603}))
        with self.assertRaises(ValueError):
            canonical_player_id(41,{41:100,100:41})


if __name__=="__main__":
    unittest.main()
