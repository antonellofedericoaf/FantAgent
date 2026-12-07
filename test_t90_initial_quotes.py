"""Initial-price isolation, annual overrides, auth, dated market identities and injury reconstruction."""
import json
import unittest
from unittest.mock import patch
from sqlalchemy import text
from managed_league_test_support import ManagedLeagueDatabaseCase
from app.services.t90_initial_quotation_service import T90InitialQuotationService,model_prediction
from app.services.t90_market_value_service import match_market_profile,name_key
from app.services.t90_initial_inputs import injury_context
from app.services.auth_service import AuthService


class InitialInputTests(unittest.TestCase):
    def test_exact_name_birth_match_rejects_ambiguity_and_wrong_birth(self):
        profile={"name":"R. Højlund","firstname":"Rasmus Winther","lastname":"Højlund","birth":{"date":"2003-02-04"}}
        candidate={"player_id":"1","name":"Rasmus Højlund"}
        key=("2003-02-04",name_key("Rasmus Hojlund"))
        self.assertEqual(match_market_profile(profile,["Rasmus Højlund"],{key:[candidate]}),candidate)
        self.assertIsNone(match_market_profile(profile,["Rasmus Højlund"],{key:[candidate,{"player_id":"2"}]}))
        self.assertIsNone(match_market_profile(profile,["Rasmus Højlund"],{("2000-02-04",key[1]):[candidate]}))

    def test_future_actual_recovery_is_not_used_as_a_preseason_prognosis(self):
        one=injury_context([{"type":"Knee","start":"2026-07-01","end":"2026-10-01"}],"2026-08-22")
        two=injury_context([{"type":"Knee","start":"2026-07-01","end":"2027-01-01"}],"2026-08-22")
        self.assertTrue(one["injured_at_cutoff"])
        self.assertEqual(one,two)
        self.assertIsNone(one["future_recovery_days"])
        self.assertTrue(injury_context([{"start":"2026-01-01","end":"2026-07-01"}],"2026-08-22")["recent_long_return"])
        self.assertFalse(injury_context([{"start":"2026-09-01","end":"2026-10-01"}],"2026-08-22")["injured_at_cutoff"])

    def test_market_snapshot_is_frozen_per_season_even_without_original_archive(self):
        import csv,gzip,tempfile
        from pathlib import Path
        from app.services import t90_market_value_service as market
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def write_csv(name,fields,rows):
                with gzip.open(root/(name+".csv.gz"),"wt") as f:
                    writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
            write_csv("players",["player_id","name","date_of_birth"],[
                {"player_id":"1","name":"Rasmus Højlund","date_of_birth":"2003-02-04"}])
            write_csv("player_valuations",["player_id","date","market_value_in_eur"],[
                {"player_id":"1","date":"2026-06-01","market_value_in_eur":"10000000"}])
            target={"player_id":10,"league_id":135,"season":"2026-2027","name":"Rasmus Højlund",
                    "profile":{"name":"Rasmus Højlund","birth":{"date":"2003-02-04"}}}
            with patch.object(market,"ROOT",root):
                market.snapshot.cache_clear()
                self.assertEqual(market.lookup_values([target],"2026-08-22")[10]["value_eur"],10000000)
                (root/"players.csv.gz").unlink()
                (root/"player_valuations.csv.gz").unlink()
                self.assertEqual(market.lookup_values([target],"2026-08-22")[10]["value_eur"],10000000)
            market.snapshot.cache_clear()

    def test_injury_and_recent_return_cannot_increase_the_same_forecast(self):
        from app.services.t90_initial_features import availability_adjustment
        healthy={"injury":{"injured_at_cutoff":False,"recent_long_return":False}}
        injured={"injury":{"injured_at_cutoff":True,"recent_long_return":False}}
        returning={"injury":{"injured_at_cutoff":False,"recent_long_return":True}}
        self.assertEqual(availability_adjustment(healthy,30),30)
        self.assertLess(availability_adjustment(injured,30),availability_adjustment(returning,30))
        self.assertLess(availability_adjustment(returning,30),30)
        self.assertEqual(availability_adjustment(injured,1),1)

    def test_frozen_experiments_reproduce_both_reported_errors(self):
        from pathlib import Path
        snapshot=json.loads((Path(__file__).parent/"app/config/t90_initial_experiments.json").read_text())
        self.assertEqual(snapshot["players"],519)
        for key in ("a","b"):
            error=sum(abs(r[key]-r["reference_initial"]) for r in snapshot["rows"].values())/519
            self.assertEqual(round(error,3),snapshot[key]["mae"])

    def test_role_caps_and_missing_market_remain_neutral(self):
        model={"coefficients":{"intercept":100},"features":[],"impute":{},"use_market":True}
        for role,cap in {"P":18,"D":32,"C":30,"A":35}.items():
            self.assertEqual(model_prediction({"role":role,"features":{},"market_adjustment":0},model),cap)
        model["coefficients"]["intercept"]=20
        self.assertEqual(model_prediction({"role":"A","features":{}},model),20)


class HistoricalFetcherTests(unittest.TestCase):
    def make_fetcher(self,end="2025-12-15",returned_id=7):
        from unittest.mock import MagicMock
        from app.services.t90_historical_fetcher import T90HistoricalFetcher
        inputs={"histories":{},"injuries":{},"team_games":{},"league_meta":{},"cached_ids":set()}
        client=MagicMock()
        def get(endpoint,**params):
            if endpoint=="players":return [{"player":{"id":returned_id},"statistics":[{
                "league":{"id":98,"season":2025},"team":{"id":100},"games":{"minutes":2000}}]}]
            if endpoint=="leagues":return [{"league":{"id":98,"type":"League"},"country":{"name":"Japan"},
                "seasons":[{"year":2025,"end":end,"coverage":{"players":True}}]}]
            if endpoint=="sidelined":return []
            raise AssertionError(endpoint)
        client.get.side_effect=get
        client.get_object.return_value={"fixtures":{"played":{"total":34}}}
        engine=MagicMock()
        with patch("app.services.t90_historical_fetcher.local_prior_inputs",return_value=inputs):
            fetcher=T90HistoricalFetcher([],2025,engine=engine,client=client)
        return fetcher,client

    def test_full_player_year_upgrade_does_not_stop_at_a_local_league_spell(self):
        fetcher,client=self.make_fetcher()
        fetcher.complete_player_year=True
        fetcher.inputs["cached_ids"]={7}
        fetcher.inputs["histories"]={7:[{"league":{"id":135}}]}
        self.assertEqual(fetcher.import_player({"api_player_id":7,"cutoff":"2026-08-22"}),"imported")
        self.assertTrue(any(call.args[0]=="players" for call in client.get.call_args_list))
        self.assertIn(7,fetcher.inputs["cached_complete_ids"])

    def test_calendar_year_history_is_allowed_and_exact_id_is_cached(self):
        fetcher,client=self.make_fetcher()
        target={"api_player_id":7,"cutoff":"2026-08-22"}
        self.assertEqual(fetcher.import_player(target),"imported")
        count=client.get.call_count
        self.assertEqual(fetcher.import_player(target),"cached")
        self.assertEqual(client.get.call_count,count)

    def test_unfinished_season_and_wrong_identity_are_not_used(self):
        from app.collectors.api_football.client import ApiFootballError
        fetcher,_=self.make_fetcher(end="2026-12-15")
        self.assertEqual(fetcher.import_player({"api_player_id":7,"cutoff":"2026-08-22"}),"no_covered_history")
        fetcher,_=self.make_fetcher(returned_id=8)
        with self.assertRaises(ApiFootballError):
            fetcher.import_player({"api_player_id":7,"cutoff":"2026-08-22"})


class InitialQuotationDatabaseTests(ManagedLeagueDatabaseCase):
    migration_files=["061_managed_leagues_and_publications.sql","062_managed_league_integrity.sql",
        "065_league_team_invitations.sql","066_listone_leagues.sql","069_t90_competition_imports.sql",
        "070_t90_competition_ratings.sql","072_t90_quotation_scale.sql","075_t90_initial_quotations.sql"]

    def setUp(self):
        super().setUp()
        self.enterContext(patch("app.services.t90_quotation_service.default_engine",self.engine))
        self.output=[{"league":39,"season":"2026-2027","player":10,"price":11,"model":"test-initial",
            "features":json.dumps({"role":"P","confidence":"high","experimental":True})}]
        self.enterContext(patch.object(T90InitialQuotationService,"calculate",side_effect=lambda:self.output))
        self.service=T90InitialQuotationService("premier-league","2026-2027",self.engine)
        with self.engine.begin() as c:
            c.execute(text("TRUNCATE t90_initial_quotation_changes,t90_initial_quotations"))
            c.execute(text("UPDATE saas_users SET is_superuser=true WHERE id=502"))
            c.execute(text("""INSERT INTO saas_users(id,email,display_name,password_hash,role,plan,status)
                VALUES(506,'admin-qa@example.invalid','Admin QA','unused','admin','basic','active')
                ON CONFLICT(id) DO NOTHING"""))
        self.service.recompute()
        self.url="/api/admin/t90-leagues/premier-league/initial-quotations/10?season=2026-2027"

    def test_override_lock_restore_revision_audit_and_current_price_isolation(self):
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))
        payload={"price":16,"revision":1,"reason":"Prova blocco iniziale"}
        response=self.client.patch(self.url,json=payload)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(self.service.rows()[10]["is_locked"])
        self.assertEqual(self.client.patch(self.url,json=payload).status_code,409)
        self.output[0]["price"]=18
        self.service.recompute()
        self.assertEqual(self.service.rows()[10]["price"],16)
        self.assertEqual(self.service.rows()[10]["generated_price"],11)
        response=self.client.patch(self.url,json={"price":None,"revision":2,"reason":"Ripristino iniziale modello"})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.service.rows()[10]["price"],18)
        self.assertFalse(self.service.rows()[10]["is_locked"])
        history=self.client.get(self.url.replace("?","/history?"))
        self.assertEqual(len(history.json()["items"]),2)
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM t90_competition_quotations")).scalar(),0)

    def test_permissions_scope_and_cross_origin(self):
        payload={"price":16,"revision":1,"reason":"Verifica accesso iniziale"}
        for uid,expected in [(None,401),(501,403),(503,403),(506,403),(504,403)]:
            self.client.cookies.clear()
            if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            response=self.client.patch(self.url,json=payload)
            self.assertEqual(response.status_code,expected,response.text)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))
        self.assertEqual(self.client.patch(self.url,json=payload,headers={"Origin":"https://external.invalid"}).status_code,403)
        self.assertEqual(self.client.patch(self.url.replace("premier-league","serie-a"),json=payload).status_code,404)
        self.assertEqual(self.client.patch(self.url,json={**payload,"price":61}).status_code,422)
        self.assertEqual(self.client.patch(self.url,json={**payload,"price":True}).status_code,422)


if __name__=="__main__":unittest.main()
