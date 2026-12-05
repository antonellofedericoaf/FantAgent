
"""Administrative trial changes affect current sessions and preserve paid access."""
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from sqlalchemy import text
from managed_league_test_support import ManagedLeagueDatabaseCase,run,rows,one,AuthService
from app.services.admin_user_service import AdminUserService
from app.services.premium_trial_service import PremiumTrialService
from app.services.entitlement_service import EntitlementService

class AdminUserTests(ManagedLeagueDatabaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.engine.begin() as c:
            for table in ["premium_trials","admin_user_audit"]:
                c.exec_driver_sql("CREATE TABLE "+table+"(LIKE public."+table+" INCLUDING DEFAULTS INCLUDING INDEXES)")

    def setUp(self):
        super().setUp()
        with self.engine.begin() as c:
            run(c,"DELETE FROM premium_trials")
            run(c,"DELETE FROM admin_user_audit")
            run(c,"DELETE FROM billing_customers")
            run(c,"UPDATE saas_users SET plan='basic',role='user',status='active',admin_revision=0")
            run(c,"UPDATE saas_users SET role='admin' WHERE id=502")
            run(c,"UPDATE saas_users SET plan='premium' WHERE id=503")
            run(c,"UPDATE saas_users SET status='suspended' WHERE id=504")
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))

    def revision(self,user=501):
        with self.engine.connect() as c:return one(c,"SELECT admin_revision FROM saas_users WHERE id=:u",u=user)["admin_revision"]

    def test_self_started_trial_visible_in_admin_and_effective_plan(self):
        PremiumTrialService.start(self.owner)
        users=self.client.get("/api/admin/users").json()
        row=next(r for r in users if r["id"]==501)
        self.assertEqual(row["plan"],"basic")
        self.assertEqual(row["premium_source"],"trial")
        self.assertEqual(row["effective_plan"],"premium")
        self.assertEqual(row["trial"]["state"],"active")
        self.assertTrue(row["trial"]["ever_claimed"])
        history=self.client.get("/api/admin/users/501/history").json()["events"]
        self.assertEqual(history[0]["action"],"TRIAL_STARTED")

    def test_revoke_reset_and_restart_apply_to_existing_session(self):
        PremiumTrialService.start(self.owner)
        token=AuthService()._token(501)
        self.assertEqual(AuthService().user_from_token(token)["premium_source"],"trial")
        AdminUserService.trial(501,self.admin,"revoke",7,self.revision())
        self.assertEqual(AuthService().user_from_token(token)["plan"],"basic")
        with self.assertRaises(HTTPException):PremiumTrialService.start(self.owner)
        AdminUserService.trial(501,self.admin,"reset",7,self.revision())
        status=PremiumTrialService.status(self.owner)
        self.assertTrue(status["eligible"])
        row=next(r for r in AdminUserService.list() if r["id"]==501)
        self.assertTrue(row["trial"]["ever_claimed"])
        self.assertFalse(row["trial"]["claimed"])
        AdminUserService.trial(501,self.admin,"grant",3,self.revision())
        self.assertEqual(AuthService().user_from_token(token)["plan"],"premium")
        self.assertEqual(PremiumTrialService.status(self.owner)["duration_days"],3)

    def test_trial_changes_preserve_manual_premium(self):
        AdminUserService.trial(503,self.admin,"grant",7,self.revision(503))
        AdminUserService.trial(503,self.admin,"revoke",7,self.revision(503))
        user=AuthService().user_from_token(AuthService()._token(503))
        self.assertEqual(user["premium_source"],"grant")
        self.assertEqual(user["plan"],"premium")

    def test_stale_revision_and_nonadmin_requests(self):
        for who,expected in [(None,401),(501,403),(503,403),(504,403)]:
            self.client.cookies.clear()
            if who:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(who))
            response=self.client.post("/api/admin/users/501/trial",json={"action":"grant","days":7,"revision":0})
            self.assertEqual(response.status_code,expected,response.text[:100])
        self.client.cookies.clear();self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))
        response=self.client.post("/api/admin/users/501/trial",json={"action":"grant","days":7,"revision":0})
        self.assertEqual(response.status_code,200)
        stale=self.client.post("/api/admin/users/501/trial",json={"action":"reset","days":7,"revision":0})
        self.assertEqual(stale.status_code,409)
        self.assertEqual(self.client.post("/api/admin/users/501/trial",headers={"Origin":"https://evil.invalid"},json={"action":"reset","days":7,"revision":1}).status_code,403)

    def test_patch_only_changed_fields_does_not_remove_trial(self):
        PremiumTrialService.start(self.owner)
        response=self.client.patch("/api/admin/users/501",json={"status":"suspended","revision":self.revision()})
        self.assertEqual(response.status_code,200,response.text)
        with self.engine.connect() as c:
            self.assertEqual(one(c,"SELECT plan FROM saas_users WHERE id=501")["plan"],"basic")
            self.assertIsNotNone(one(c,"SELECT user_id FROM premium_trials WHERE user_id=501"))
        response=self.client.patch("/api/admin/users/502",json={"role":"user","revision":self.revision(502)})
        self.assertEqual(response.status_code,400)

    def test_two_admin_actions_same_revision_only_one_wins(self):
        def grant(_):
            try:return AdminUserService.trial(501,self.admin,"grant",7,0)
            except HTTPException as error:return error.status_code
        with ThreadPoolExecutor(2) as pool:
            result=list(pool.map(grant,[0,1]))
        self.assertEqual(sum(isinstance(x,dict) for x in result),1)
        self.assertIn(409,result)

    def test_revoking_trial_keeps_paid_subscription(self):
        import os
        scope=os.getenv("BILLING_MODE","test")+":"+(os.getenv("STRIPE_ACCOUNT_ID","") or "isolated_trial")
        with self.engine.begin() as c:
            run(c,"""INSERT INTO billing_customers(user_id,customer_id,subscription_status,current_period_end,provider_scope)
                VALUES(501,'test_trial_customer','active',now()+interval '10 days',:scope)""",scope=scope)
        AdminUserService.trial(501,self.admin,"grant",7,self.revision())
        AdminUserService.trial(501,self.admin,"revoke",7,self.revision())
        user=AuthService().user_from_token(AuthService()._token(501))
        self.assertEqual(user["premium_source"],"subscription")
        self.assertEqual(user["plan"],"premium")

    def test_suspended_and_admin_cannot_receive_trial(self):
        for target in [502,504]:
            with self.assertRaises(HTTPException):
                AdminUserService.trial(target,self.admin,"grant",7,self.revision(target))
