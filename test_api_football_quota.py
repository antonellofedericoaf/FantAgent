"""Daily allowance, provider observations and concurrent processes without live requests."""
import secrets,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock,patch
from concurrent.futures import ThreadPoolExecutor
import requests
from sqlalchemy import create_engine,text
from app.database.connection import engine as real_engine
from app.services.api_football_quota_service import ApiFootballQuotaService,DailyQuotaExceeded
from app.collectors.api_football.client import ApiFootballClient,ApiFootballQuotaError,ApiFootballError

class ApiFootballQuotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema="test_api_quota_"+secrets.token_hex(5)
        with real_engine.begin() as c:c.exec_driver_sql("CREATE SCHEMA "+cls.schema)
        cls.engine=create_engine(real_engine.url,connect_args={"options":"-csearch_path="+cls.schema+",public"})
        with cls.engine.begin() as c:c.exec_driver_sql(Path("app/database/migrations/067_api_football_daily_quota.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        with real_engine.begin() as c:c.exec_driver_sql("DROP SCHEMA "+cls.schema+" CASCADE")
    def setUp(self):
        with self.engine.begin() as c:c.exec_driver_sql("TRUNCATE api_football_daily_usage")
        self.quota=ApiFootballQuotaService(self.engine)
    def client(self,max_requests=None,remaining=7499):
        session=Mock()
        response=Mock(status_code=200,headers={"x-ratelimit-requests-limit":"7500","x-ratelimit-requests-remaining":str(remaining)})
        response.json.return_value={"response":[{"id":1}],"paging":{"total":1}}
        session.get.return_value=response
        return ApiFootballClient(api_key="test-key",session=session,quota=self.quota,max_requests=max_requests),session
    def test_usage_survives_new_service_and_respects_provider_usage(self):
        day=self.quota.reserve();self.quota.observe(day,7500,7380)
        self.assertEqual(ApiFootballQuotaService(self.engine).status()["used"],120)
        self.assertEqual(self.quota.status()["remaining"],7380)
        day=self.quota.reserve();self.quota.observe(day,7500,7379)
        self.assertEqual(self.quota.status()["used"],121)
    def test_concurrent_callers_cannot_exceed_daily_limit(self):
        today=datetime.now(timezone.utc).date()
        with self.engine.begin() as c:c.execute(text("INSERT INTO api_football_daily_usage(day,used) VALUES(:d,7499)"),{"d":today})
        def reserve(_):
            try:return ApiFootballQuotaService(self.engine).reserve()
            except DailyQuotaExceeded:return None
        with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(reserve,range(16)))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(self.quota.status()["used"],7500)
    def test_out_of_order_provider_headers_never_restore_allowance(self):
        a=self.quota.reserve();b=self.quota.reserve()
        self.quota.observe(b,7500,7380);before=self.quota.status()["remaining"]
        self.quota.observe(a,7500,7381)
        self.assertLessEqual(self.quota.status()["remaining"],before)
    def test_utc_day_reset_uses_new_bucket(self):
        now=datetime(2026,12,5,23,59,tzinfo=timezone.utc)
        with patch("app.services.api_football_quota_service.utc_now",return_value=now):
            day=self.quota.reserve();self.quota.observe(day,7500,0)
            self.assertEqual(self.quota.status()["remaining"],0)
        with patch("app.services.api_football_quota_service.utc_now",return_value=now+timedelta(minutes=2)):
            self.assertEqual(self.quota.status()["used"],0);self.quota.reserve()
            self.assertEqual(self.quota.status()["used"],1)
    def test_provider_lower_limit_and_network_failures_remain_charged(self):
        day=self.quota.reserve();self.quota.observe(day,100,0)
        with self.assertRaises(DailyQuotaExceeded):self.quota.reserve()
        with self.engine.begin() as c:c.exec_driver_sql("TRUNCATE api_football_daily_usage")
        client,session=self.client();session.get.side_effect=requests.Timeout()
        with self.assertRaises(ApiFootballError):client.get("teams")
        self.assertEqual(client.requests_made,1);self.assertEqual(self.quota.status()["used"],1)
    def test_run_limit_is_distinct_from_daily_limit(self):
        client,session=self.client(max_requests=1)
        client.get("teams")
        with self.assertRaises(ApiFootballQuotaError) as error:client.get("teams")
        self.assertEqual(error.exception.reason,"run_limit");self.assertEqual(session.get.call_count,1)
        self.assertEqual(self.quota.status()["remaining"],7499)
    def test_daily_guard_blocks_before_network_request_and_is_not_keyed_by_season(self):
        day=self.quota.reserve();self.quota.observe(day,7500,0)
        for season in [2026,2025]:
            client,session=self.client()
            with self.assertRaises(ApiFootballQuotaError) as error:client.get("teams",season=season)
            self.assertEqual(error.exception.reason,"daily");session.get.assert_not_called()
    def test_default_no_longer_uses_legacy_small_environment_budget(self):
        with patch.dict("os.environ",{"API_FOOTBALL_MAX_REQUESTS":"90"}):
            client,_=self.client()
        self.assertEqual(client.max_requests,7500)

if __name__=="__main__":unittest.main()
