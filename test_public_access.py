"""PostgreSQL integration tests in a disposable schema; never modify real accounts."""
import concurrent.futures
import copy
import secrets
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from starlette.requests import Request

from app.database.connection import engine as real_engine
from app.services.auth_service import AuthService
from app.services.clerk_auth_service import ClerkAuthService
from app.services.entitlement_service import EntitlementService
from app.services.guest_profile_service import GuestProfileService
from app.services.premium_trial_service import PremiumTrialService
from app.services.site_access_service import SiteAccessService
from app.web.main import app


class PublicAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = "test_public_access_" + secrets.token_hex(6)
        with real_engine.begin() as c:
            c.execute(text("CREATE SCHEMA " + cls.schema))
        cls.addClassCleanup(cls.cleanup_schema)
        cls.engine = create_engine(real_engine.url, pool_size=12,
            connect_args={"options": "-csearch_path=" + cls.schema + ",public"})
        cls.stack = ExitStack()
        cls.stack.enter_context(patch.dict("os.environ", {
            "AUTH_PROVIDER": "local", "AUTH_SECRET": "isolated-tests-not-a-production-secret",
            "BILLING_MODE": "test", "STRIPE_ACCOUNT_ID": "test_access"}))
        for module in ["app.database.connection", "app.services.auth_service",
                       "app.services.entitlement_service", "app.services.guest_profile_service",
                       "app.services.site_access_service", "app.services.premium_trial_service","app.services.admin_user_service",
                       "app.services.billing_service"]:
            cls.stack.enter_context(patch(module + ".engine", cls.engine))
        cls.stack.enter_context(patch("app.web.main.AnalyticsService.record"))
        with cls.engine.begin() as c:
            for table in ["saas_users", "billing_customers", "players", "player_merges",
                          "player_external_identities", "api_football_datasets",
                          "entitlement_daily_usage", "entitlement_lifetime_usage", "league_simulation_trial_uses"]:
                c.execute(text("CREATE TABLE " + table + " (LIKE public." + table + " INCLUDING DEFAULTS INCLUDING INDEXES)"))
            c.exec_driver_sql(Path("app/database/migrations/057_public_access_and_premium_trials.sql").read_text())
            c.exec_driver_sql(Path("app/database/migrations/064_admin_user_trials.sql").read_text())
            for user_id, role, plan, status in [(101,"user","basic","active"),(102,"admin","basic","active"),
                                               (103,"user","premium","active"),(104,"user","basic","suspended")]:
                c.execute(text("""INSERT INTO saas_users(id,email,display_name,password_hash,role,plan,status)
                    VALUES(:id,:email,'Test access','unused',:role,:plan,:status)"""),
                    {"id":user_id,"email":str(user_id)+"@example.invalid","role":role,"plan":plan,"status":status})
            for player_id in range(1,9):
                c.execute(text("INSERT INTO players(id,name) VALUES (:id,:name)"),
                          {"id":player_id,"name":"Test player "+str(player_id)})
            c.execute(text("""INSERT INTO player_external_identities(id,player_id,source,external_id)
                VALUES(1,1,'api_football','9001')"""))
            c.execute(text("INSERT INTO player_merges(id,source_player_id,target_player_id,reason) VALUES (1,8,1,'isolated test')"))

    @classmethod
    def cleanup_schema(cls):
        cls.stack.close()
        cls.engine.dispose()
        with real_engine.begin() as c:
            c.execute(text("DROP SCHEMA " + cls.schema + " CASCADE"))

    def setUp(self):
        with self.engine.begin() as c:
            for table in ["admin_user_audit","premium_trials","guest_profile_views","guest_profile_sessions","billing_customers"]:
                c.execute(text("DELETE FROM "+table))
            c.execute(text("""UPDATE site_access_settings SET pages='{}',revision=1,guest_profile_limit=3,
                trial_enabled=TRUE,trial_days=7 WHERE id=1"""))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def login(self, user_id=101):
        self.client.cookies.set(AuthService.COOKIE_NAME, AuthService()._token(user_id))

    def settings(self, **changes):
        config = SiteAccessService.get()
        config.update(changes)
        return SiteAccessService.update(config, {"id":102,"role":"admin"})

    @staticmethod
    def request(cookie=None, path="/api/players/1/profile"):
        headers = [(b"host", b"testserver")]
        if cookie:
            headers.append((b"cookie", (GuestProfileService.COOKIE+"="+cookie).encode()))
        return Request({"type":"http","method":"GET","scheme":"http","server":("testserver",80),
                        "path":path,"query_string":b"","headers":headers})

    def test_guest_bootstrap_and_current_season(self):
        self.assertEqual(self.client.get("/app").status_code,200)
        account = self.client.get("/api/account").json()
        self.assertEqual(account["access"]["allowed_pages"],["current-season","league-simulator","fantacalcio","player-profile","fantacalcio-elevens"])
        self.assertEqual(account["guest_profiles"]["remaining"],3)
        rows = self.client.get("/api/seasons").json()
        self.assertEqual([r["value"] for r in rows],[SiteAccessService.current_season()])
        self.assertEqual(self.client.get("/api/football/season?season=2025-2026").status_code,401)
        self.assertEqual(self.client.post("/api/account/trial").status_code,401)
        for url in ["/api/jobs","/api/admin/access-settings","/api/football/data?season=2026-2027&kind=players",
                    "/api/fantacalcio/squad/saved","/api/vt90/export?season=2026-2027"]:
            self.assertIn(self.client.get(url).status_code,(401,403))

    def test_guest_does_not_depend_on_clerk(self):
        with patch.dict("os.environ",{"AUTH_PROVIDER":"clerk"}), patch.object(
                ClerkAuthService,"user_from_request",side_effect=AssertionError("Clerk called for guest")):
            self.assertEqual(self.client.get("/api/account").status_code,200)
            self.assertEqual(self.client.get("/app").status_code,200)

    def test_suspended_sessions_cannot_become_guests(self):
        self.login(104)
        self.assertEqual(self.client.get("/api/account").status_code,403)
        self.assertEqual(self.client.get("/api/football/season?season=2026-2027").status_code,403)
        with self.assertRaises(HTTPException):
            ClerkAuthService.public_user({"status":"suspended"})

    def test_policy_applies_to_basic_premium_and_admin(self):
        config = SiteAccessService.get()
        config["pages"]["current-season"].update(basic=False,premium=False)
        self.settings(pages=config["pages"])
        with patch("app.services.football_display_service.FootballDisplayService.season",return_value={"ok":True}):
            for identity, expected in [(None,200),(101,403),(103,403),(102,200)]:
                self.client.cookies.clear()
                if identity:self.login(identity)
                self.assertEqual(self.client.get("/api/football/season?season=2026-2027").status_code,expected)
        for identity in [101,103]:
            self.login(identity)
            self.assertEqual(self.client.put("/api/admin/access-settings",json=config).status_code,403)
        self.login(102)
        self.assertEqual(self.client.get("/api/admin/access-settings").status_code,200)

    def test_settings_validation_and_stale_revision(self):
        config = SiteAccessService.get()
        saved = self.settings(trial_days=10,guest_profile_limit=2)
        self.assertEqual(saved["trial_days"],10)
        with self.assertRaises(HTTPException) as failure:
            SiteAccessService.update(config,{"id":102,"role":"admin"})
        self.assertEqual(failure.exception.status_code,409)
        for key,value in [("trial_days",0),("trial_days",91),("trial_days",True),
                          ("guest_profile_limit",-1),("trial_enabled","yes")]:
            invalid=SiteAccessService.get();invalid[key]=value
            with self.assertRaises(HTTPException):
                SiteAccessService.update(invalid,{"id":102,"role":"admin"})
        invalid=SiteAccessService.get();invalid["pages"]["analysis"]["guest"]=True
        with self.assertRaises(HTTPException):
            SiteAccessService.update(invalid,{"id":102,"role":"admin"})

    def test_distinct_player_quota_reopen_alias_and_invalid_ids(self):
        config=SiteAccessService.get();request=self.request()
        GuestProfileService.authorize_profile(request,config,player_id=1,consume=True)
        cookie=request.state.new_guest_cookie
        for kwargs in [{"player_id":1},{"player_id":8},{"external_id":9001},
                       {"player_id":2},{"player_id":3}]:
            GuestProfileService.authorize_profile(self.request(cookie),config,consume=True,**kwargs)
        self.assertEqual(GuestProfileService.status(self.request(cookie),config)["used"],3)
        with self.assertRaises(HTTPException) as failure:
            GuestProfileService.authorize_profile(self.request(cookie),config,player_id=4,consume=True)
        self.assertEqual(failure.exception.detail["code"],"guest_profile_limit")
        GuestProfileService.authorize_profile(self.request(cookie),config,player_id=1,consume=True)
        fresh=self.request()
        with self.assertRaises(HTTPException) as failure:
            GuestProfileService.authorize_profile(fresh,config,player_id=999999,consume=True)
        self.assertEqual(failure.exception.status_code,404)
        self.assertEqual(GuestProfileService.status(fresh,config)["used"],0)

    def test_auxiliary_data_cannot_bypass_quota(self):
        self.client.get("/api/account")
        for url in ["/api/football/advanced/players/1?season=2026-2027",
                    "/api/vt90/players/1/matches/1?season=2026-2027",
                    "/api/players/1/external-history?season=2026-2027"]:
            self.assertEqual(self.client.get(url).status_code,401)
        with patch("app.services.player_profile_service.PlayerProfileService.get",return_value={"id":1}):
            self.assertEqual(self.client.get("/api/players/1/profile?season=2026-2027").status_code,200)
        with patch("app.services.sofascore_advanced_service.SofascoreAdvancedService.detail",return_value={"id":1}):
            self.assertEqual(self.client.get("/api/football/advanced/players/1?season=2026-2027").status_code,200)
            self.assertEqual(self.client.get("/api/football/advanced/players/2?season=2026-2027").status_code,401)

    def test_quota_concurrent_requests_cannot_exceed_cap(self):
        request=self.request();GuestProfileService.visitor(request)
        cookie=request.state.new_guest_cookie;config=SiteAccessService.get()
        def visit(player_id):
            try:
                GuestProfileService.authorize_profile(self.request(cookie),config,player_id=player_id,consume=True)
                return True
            except HTTPException:return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
            successes=list(pool.map(visit,range(1,8)))
        self.assertEqual(sum(successes),3)
        self.assertEqual(GuestProfileService.status(self.request(cookie),config)["used"],3)

    def test_one_trial_per_account_and_exact_expiry(self):
        self.login()
        self.assertTrue(self.client.get("/api/account").json()["entitlements"]["trial"]["eligible"])
        response=self.client.post("/api/account/trial")
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json()["trial"]["active"])
        self.assertEqual(self.client.get("/api/account").json()["user"]["plan"],"premium")
        self.assertEqual(self.client.post("/api/account/trial").status_code,409)
        self.settings(trial_enabled=False,trial_days=10)
        account=self.client.get("/api/account").json()
        self.assertTrue(account["entitlements"]["trial"]["active"])
        self.assertEqual(account["entitlements"]["trial"]["duration_days"],7)
        with self.engine.begin() as c:
            c.execute(text("""UPDATE premium_trials SET started_at=CURRENT_TIMESTAMP-INTERVAL '8 days',
                expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second' WHERE user_id=101"""))
        account=self.client.get("/api/account").json()
        self.assertEqual(account["user"]["plan"],"basic")
        self.assertFalse(account["entitlements"]["trial"]["active"])
        self.assertFalse(account["entitlements"]["trial"]["eligible"])
        self.settings(trial_enabled=True)
        self.assertEqual(self.client.post("/api/account/trial").status_code,409)

    def test_trial_duration_disabled_and_simultaneous_activation(self):
        self.login();self.settings(trial_enabled=False)
        self.assertEqual(self.client.post("/api/account/trial").status_code,403)
        self.settings(trial_enabled=True,trial_days=10)
        def activate(_):
            try:PremiumTrialService.start({"id":101,"role":"user","plan":"basic"});return 200
            except HTTPException as error:return error.status_code
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(activate,range(2)))
        self.assertEqual(sorted(statuses),[200,409])
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT duration_days FROM premium_trials WHERE user_id=101")).scalar(),10)

    def test_trial_expiry_does_not_remove_paid_or_admin_grants(self):
        self.login();self.client.post("/api/account/trial")
        with self.engine.begin() as c:
            c.execute(text("""UPDATE premium_trials SET started_at=CURRENT_TIMESTAMP-INTERVAL '9 days',
                expires_at=CURRENT_TIMESTAMP-INTERVAL '1 day'"""))
            c.execute(text("""INSERT INTO billing_customers(user_id,customer_id,subscription_status,current_period_end,provider_scope)
                VALUES(101,'test_only_customer','active',CURRENT_TIMESTAMP+INTERVAL '10 days','test:test_access')"""))
        account=self.client.get("/api/account").json()
        self.assertEqual(account["user"]["plan"],"premium")
        self.assertEqual(account["user"]["premium_source"],"subscription")
        for user_id in [102,103]:
            self.login(user_id)
            self.assertEqual(self.client.get("/api/account").json()["user"]["plan"],"premium")
            self.assertEqual(self.client.post("/api/account/trial").status_code,409)

    def test_trial_enables_full_previews_and_page_then_expires(self):
        config=SiteAccessService.get()
        config["pages"]["current-season"]["basic"]=False
        self.settings(pages=config["pages"])
        self.login()
        self.assertEqual(self.client.get("/api/football/season?season=2026-2027").status_code,403)
        self.client.post("/api/account/trial")
        user=self.client.get("/api/account").json()["user"]
        payload={"rows":[{"id":i} for i in range(20)]}
        self.assertEqual(len(EntitlementService.preview(user,payload,"deals")["rows"]),20)
        with patch("app.services.football_display_service.FootballDisplayService.season",return_value={}):
            self.assertEqual(self.client.get("/api/football/season?season=2026-2027").status_code,200)
        with self.engine.begin() as c:
            c.execute(text("""UPDATE premium_trials SET started_at=CURRENT_TIMESTAMP-INTERVAL '8 days',
                expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second' WHERE user_id=101"""))
        user=self.client.get("/api/account").json()["user"]
        self.assertEqual(len(EntitlementService.preview(user,payload,"deals")["rows"]),EntitlementService.limits()["deals"])
        self.assertEqual(self.client.get("/api/football/season?season=2026-2027").status_code,403)

    def test_trial_can_convert_to_payment_but_not_create_duplicate_subscription(self):
        from app.services.billing_service import BillingService
        self.login();self.client.post("/api/account/trial")
        user=self.client.get("/api/account").json()["user"]
        service=BillingService();service.enabled=True
        def provider(method,path,*args,**kwargs):
            if path=="customers":return {"id":"test_customer"}
            if path=="checkout/sessions":
                return {"id":"test_checkout","url":"https://checkout.stripe.com/test-only","expires_at":9999999999}
            if path=="subscriptions":return {"data":[{"id":"test_subscription","status":"active"}]}
            raise AssertionError("Unexpected provider operation: "+path)
        with patch.object(service,"_account_scope",return_value="test:test_access"), patch.object(
                service,"_catalog_price",return_value="test_price"), patch.object(service,"_api",side_effect=provider):
            result=service.checkout(user)
            self.assertEqual(result["url"],"https://checkout.stripe.com/test-only")
            with self.assertRaises(HTTPException) as failure:service.checkout(user)
            self.assertEqual(failure.exception.status_code,409)


if __name__ == "__main__":
    unittest.main()

    def test_absolute_elevens_public_and_other_comparisons_admin_by_default(self):
        fake = {"criteria":{}, "definitions":{"absolute":"A","price":"P","trend":"T"},
                "absolute":{"best":{},"worst":{}}, "price":{"best":{},"worst":{}},
                "trend":{"best":{},"worst":{}}}
        with patch("app.web.main._canonical_deals",return_value={"rows":[]}), patch(
                "app.services.fantacalcio_insights_service.FantacalcioInsightsService.build",return_value=fake):
            from app.services.response_cache import ResponseCache
            ResponseCache.clear()
            for uid in [None,101,103,102]:
                self.client.cookies.clear()
                if uid:self.login(uid)
                response=self.client.get("/api/fantacalcio/insights?season=2026-2027&kind=absolute")
                self.assertEqual(response.status_code,200,response.text)
                self.assertIn("absolute",response.json())
                self.assertNotIn("price",response.json())
                self.assertNotIn("trend",response.json())
                response=self.client.get("/api/fantacalcio/insights?season=2026-2027&kind=price")
                self.assertEqual(response.status_code,200 if uid==102 else 401 if uid is None else 403)
            config=SiteAccessService.get()
            config["pages"]["fantacalcio-elevens-price"]["basic"]=True
            self.settings(pages=config["pages"])
            self.login(101)
            response=self.client.get("/api/fantacalcio/insights?season=2026-2027&kind=price")
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn("price",response.json())
            self.assertNotIn("absolute",response.json())

    def test_admin_pages_cannot_be_enabled_for_other_plans(self):
        for uid in [101,103]:
            self.login(uid)
            for url in ["/api/football/catalog","/api/football/data?kind=players&season=2026-2027",
                        "/api/vt90/review","/api/admin/analytics","/api/overview","/api/jobs"]:
                self.assertEqual(self.client.get(url).status_code,403,url)
        catalogue=SiteAccessService.get()["catalogue"]
        self.assertTrue(any(p["key"]=="football-data" and p["admin_only"] for p in catalogue))
