"""T90-only VT90/price drafts, server-side admin controls and legacy isolation."""
from copy import deepcopy
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import text
from managed_league_test_support import ManagedLeagueDatabaseCase
from test_t90_competition_import import FakeClient, fixture
from app.services.t90_competition_store import T90CompetitionStore
from app.services.t90_competition_import_service import T90CompetitionImportService
from app.services.t90_competition_rating_service import T90CompetitionRatingService, fixture_ratings
from app.services.t90_competition_data_service import T90CompetitionDataService
from app.services.t90_quotation_service import T90QuotationService, draft_price
from app.services.auth_service import AuthService


class RichClient(FakeClient):
    def get(self, endpoint, **params):
        data = super().get(endpoint, **params)
        if endpoint == "players/squads":
            for row in data:
                for player in row["players"]:player["position"]="Midfielder"
        if endpoint == "fixtures" and "league" not in params:
            for row in data:
                row["goals"] = {"home": 1, "away": 0}
                row["fixture"]["status"]["elapsed"] = 90
                row["events"][0]["player"]["id"] = 100
                row["events"][0]["detail"] = "Normal Goal"
                row["events"][0]["time"] = {"elapsed": 20, "extra": None}
                for group in row["players"]:
                    for member in group["players"]:
                        stats = member["statistics"][0]
                        stats.update(
                            goals={"total": int(member["player"]["id"]==100), "assists": 0, "conceded": 0, "saves": 0},
                            cards={"yellow": 0, "red": 0}, penalty={"scored": 0, "missed": 0, "saved": 0, "commited": 0},
                            shots={"total": 1, "on": 1}, passes={"total": 40, "accuracy": 35, "key": 1},
                            tackles={"total": 2, "interceptions": 1, "blocks": 0}, duels={"total": 6, "won": 3},
                            dribbles={"attempts": 2, "success": 1, "past": 0}, fouls={"committed": 1, "drawn": 1})
                        stats["games"]["rating"] = "7.0"
        return data


class ConnectedTests(ManagedLeagueDatabaseCase):
    migration_files = ["061_managed_leagues_and_publications.sql", "062_managed_league_integrity.sql",
                       "065_league_team_invitations.sql", "066_listone_leagues.sql",
                       "069_t90_competition_imports.sql", "070_t90_competition_ratings.sql", "072_t90_quotation_scale.sql", "075_t90_initial_quotations.sql"]

    def setUp(self):
        super().setUp()
        with self.engine.begin() as c:
            for table in ["t90_competition_quotation_changes", "t90_competition_quotations",
                          "t90_competition_ratings", "t90_competition_datasets",
                          "t90_competition_responses", "t90_competition_import_runs"]:
                c.execute(text("DELETE FROM "+table))
        for module in ["t90_competition_data_service", "t90_competition_rating_service", "t90_quotation_service"]:
            self.enterContext(patch("app.services."+module+".default_engine", self.engine))
        with self.engine.begin() as c:c.execute(text("UPDATE saas_users SET is_superuser=true WHERE id=502"))
        self.store = T90CompetitionStore(39, "2026-2027", self.engine)
        T90CompetitionImportService("premier-league", "2026-2027", store=self.store, client=RichClient()).run()
        self.ratings = T90CompetitionRatingService("premier-league", "2026-2027", self.engine)
        self.prices = T90QuotationService("premier-league", "2026-2027", self.engine)
        self.ratings.recompute()
        self.prices.recompute()
        self.base = "/api/leagues/competitions/premier-league"
        self.admin_base = "/api/admin/t90-leagues/premier-league/quotations/"
        self.query = "?season=2026-2027"

    def test_reads_pure_provisional_votes_only_and_ignores_provider_rating(self):
        result = self.client.get(self.base+"/fixtures/100"+self.query)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(len(result.json()["players"]), 22)
        self.assertFalse(result.json()["official"])
        self.assertTrue(all(p["vt90"] is not None for p in result.json()["players"]))
        payload = RichClient().get("fixtures", id=100)[0]
        before = fixture_ratings(payload)
        for group in payload["players"]:
            for player in group["players"]:
                player["statistics"][0]["games"]["rating"] = "1.0"
        after = fixture_ratings(payload)
        self.assertEqual([p["vt90"] for p in before], [p["vt90"] for p in after])
        self.assertNotIn("calibrazione", __import__("json").loads(before[0]["breakdown"]))
        self.assertEqual(self.client.get(self.base+"/fixtures/101"+self.query).json()["players"], [])

    def test_no_cross_season_or_competition_and_stale_vote_hidden(self):
        self.assertEqual(self.client.get(self.base+"/summary?season=2025-2026").status_code, 404)
        self.assertEqual(self.client.get(self.base.replace("premier-league","la-liga")+"/summary"+self.query).status_code, 404)
        with self.engine.begin() as c:
            c.execute(text("""UPDATE t90_competition_datasets SET payload=jsonb_set(payload,'{goals,home}','2')
                WHERE kind='fixture_detail' AND league_id=39"""))
        self.assertEqual(self.client.get(self.base+"/fixtures/100/players/100/vote"+self.query).status_code, 404)

    def test_admin_override_audited_revision_guard_and_preserved_on_recompute(self):
        self.client.cookies.set(AuthService.COOKIE_NAME, AuthService()._token(502))
        row = self.prices.listing()["items"][0]
        url = self.admin_base+str(row["player_id"])+self.query
        payload = {"price": 14, "revision": row["revision"], "reason": "Verifica prezzo del test"}
        saved = self.client.patch(url, json=payload)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(self.client.patch(url, json=payload).status_code, 409)
        self.prices.recompute()
        current = next(r for r in self.prices.listing()["items"] if r["player_id"]==row["player_id"])
        self.assertEqual(current["price"], 14)
        payload.update(price=None, revision=current["revision"], reason="Ripristino valore automatico")
        self.assertEqual(self.client.patch(url, json=payload).status_code, 200)
        hist = self.client.get(self.admin_base+str(row["player_id"])+"/history"+self.query)
        self.assertEqual(len(hist.json()["items"]), 2)
        self.assertEqual(hist.json()["items"][0]["actor_id"], 502)

    def test_read_and_admin_access_and_cross_origin(self):
        row = self.prices.listing()["items"][0]
        edit = self.admin_base+str(row["player_id"])+self.query
        for uid, read_status, edit_status in [(None,401,401),(501,200,403),(503,200,403),(502,200,200),(504,403,403)]:
            with self.subTest(uid=uid):
                self.client.cookies.clear()
                if uid:self.client.cookies.set(AuthService.COOKIE_NAME, AuthService()._token(uid))
                response=self.client.get(self.base+"/quotations"+self.query)
                self.assertEqual(response.status_code, read_status, response.text)
                current = next(r for r in self.prices.listing()["items"] if r["player_id"]==row["player_id"])
                response=self.client.patch(edit,json={"price":12,"revision":current["revision"],"reason":"Controllo permessi utente"})
                self.assertEqual(response.status_code, edit_status, response.text)
        self.client.cookies.set(AuthService.COOKIE_NAME, AuthService()._token(502))
        self.assertEqual(self.client.patch(edit,json={"price":True,"revision":1,"reason":"Prezzo non valido"}).status_code,422)
        self.assertEqual(self.client.patch(edit,json={"price":61,"revision":1,"reason":"Oltre tetto strutturale"}).status_code,422)
        self.assertEqual(self.client.patch(edit,json={"price":12,"revision":1,"reason":"Origine non valida"},headers={"Origin":"https://external.invalid"}).status_code,403)
        self.client.cookies.set(AuthService.COOKIE_NAME, AuthService()._token(501))
        self.assertNotIn("manual_reason", self.client.get(self.base+"/quotations"+self.query).json()["items"][0])
        with self.engine.begin() as c:
            c.execute(text("UPDATE site_access_settings SET pages=CAST(:data AS jsonb)"), {"data": __import__("json").dumps({"managed-leagues":{"guest":False,"basic":False,"premium":True}})})
        self.assertEqual(self.client.get(self.base+"/summary"+self.query).status_code,403)

    def test_regular_admin_cannot_edit_prices_or_demote_superuser(self):
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO saas_users(id,email,display_name,password_hash,role,plan,status)
                VALUES(506,'admin-qa@example.invalid','Admin QA','unused','admin','basic','active')
                ON CONFLICT(id) DO NOTHING"""))
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(506))
        row=self.prices.listing()["items"][0]
        self.assertEqual(self.client.patch(self.admin_base+str(row["player_id"])+self.query,
            json={"price":15,"revision":row["revision"],"reason":"Tentativo admin ordinario"}).status_code,403)
        from app.services.admin_user_service import AdminUserService
        with self.assertRaises(HTTPException) as error:
            AdminUserService.update(502,{"id":506},{"status":"suspended"})
        self.assertEqual(error.exception.status_code,403)

    def test_prices_are_drafts_do_not_change_legacy_tables_and_recompute_idempotent(self):
        with self.engine.connect() as c:
            before={table:c.execute(text("SELECT count(*) FROM "+table)).scalar() for table in [
                "fantacalcio_quotation_snapshots","vt90_ratings","league_rosters","league_results"]}
        one=self.prices.listing()
        self.assertTrue(one["draft"]);self.assertFalse(one["active_in_game"])
        self.prices.recompute();self.ratings.recompute()
        self.assertEqual(one, self.prices.listing())
        with self.engine.connect() as c:
            for table,value in before.items():
                self.assertEqual(c.execute(text("SELECT count(*) FROM "+table)).scalar(),value)
        self.assertLess(draft_price("A",6,6,.1,.1),draft_price("A",8,8,.8,1))
        self.assertEqual(draft_price("A",6,6,0,0),1)

    def test_serie_a_quote_comparison_does_not_use_reference_prices_as_inputs(self):
        from collections import defaultdict
        from app.services.t90_serie_a_quotation_source import T90SerieAQuotationSource
        data=defaultdict(list)
        payload={"fixture":{"id":100,"date":"2026-09-01T10:00:00+00:00","status":{"short":"FT"}},
                 "teams":{"home":{"id":1},"away":{"id":2}}}
        data["fixture"]=[{"external_fixture_id":100,"payload":payload}]
        for pid,role,resolved in [(10,"Attacker",True),(20,"Goalkeeper",True),(30,"Defender",False)]:
            data["squad_player"].append({"external_player_id":pid,"external_team_id":1,
                "payload":{"position":role,"name":"Player "+str(pid),"identity_resolved":resolved}})
            data["player_profile"].append({"external_player_id":pid,"payload":{"firstname":"First Middle","lastname":"Family","name":"F. Family"}})
        fake=__import__("unittest.mock",fromlist=["Mock"]).Mock()
        fake.scope={"league":135,"season":"2026-2027"};fake.league=135;fake.season="2026-2027"
        fake.data.return_value=data
        fake.reference={10:{"reference_price":42},20:{"reference_price":18},30:{"reference_price":5}}
        fake.ratings.return_value=[{"player_id":10,"team_id":1,"fixture_id":100,"vt90":7.5,"fantasy_vote":9.,
            "minutes":90,"source_hash":"stable","input_data":{"gol_subiti":None}},
            {"player_id":20,"team_id":1,"fixture_id":100,"vt90":7.,"fantasy_vote":3.,
             "minutes":90,"source_hash":"keeper","input_data":{"gol_subiti":4}}]
        with patch("app.services.t90_serie_a_quotation_source.T90SerieAQuotationSource",return_value=fake):
            service=T90QuotationService("serie-a","2026-2027",self.engine)
            service.recompute();first={p["player_id"]:p for p in service.listing()["items"]}
            self.assertIsNone(first[30]["generated_price"])
            self.assertEqual(first[20]["performance_basis"],"VT90")
            fake.reference[10]["reference_price"]=1
            fake.ratings.return_value[1]["fantasy_vote"]=-9.
            service.recompute();after={p["player_id"]:p for p in service.listing()["items"]}
            self.assertEqual(first[10]["generated_price"],after[10]["generated_price"])
            self.assertEqual(first[20]["generated_price"],after[20]["generated_price"])
            self.assertNotEqual(first[10]["difference"],after[10]["difference"])
