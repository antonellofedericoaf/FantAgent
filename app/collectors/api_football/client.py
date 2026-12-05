"""API-Sports v3 client. Credentials are sent only in a request header."""
import os
import re
import threading
import time

import requests
from dotenv import load_dotenv


class ApiFootballError(RuntimeError):
    pass


class ApiFootballQuotaError(ApiFootballError):
    def __init__(self,message,reason):
        super().__init__(message)
        self.reason=reason

class ApiFootballClient:
    BASE_URL = "https://v3.football.api-sports.io"
    _request_lock = threading.Lock()

    def __init__(self, api_key=None, session=None, max_requests=None, minimum_interval=0, quota=None):
        load_dotenv()
        self.api_key = api_key if api_key is not None else os.getenv("API_FOOTBALL_KEY", "")
        self.session = session or requests.Session()
        from app.services.api_football_quota_service import ApiFootballQuotaService,DAILY_LIMIT
        self.quota=quota if quota is not None else ApiFootballQuotaService()
        self.daily_exhausted=False
        self.max_requests = int(max_requests if max_requests is not None else DAILY_LIMIT)
        if self.max_requests < 1:
            raise ValueError("API_FOOTBALL_MAX_REQUESTS deve essere positivo.")
        self.requests_made = 0
        self.remaining = None
        self.rate_remaining = None
        self.minimum_interval = max(0, float(minimum_interval))
        self._last_request_at = 0

    @property
    def configured(self):
        return bool(self.api_key.strip())

    def require_configured(self):
        if not self.configured:
            raise ApiFootballError("Configura API_FOOTBALL_KEY sul server prima di importare dati.")

    def get(self, endpoint, **params):
        return self._get(endpoint, object_response=False, **params)

    def get_object(self, endpoint, **params):
        """Some documented endpoints (teams/statistics) return a single object."""
        return self._get(endpoint, object_response=True, **params)

    def _get(self, endpoint, object_response=False, **params):
        self.require_configured()
        if not re.fullmatch(r"[a-z]+(?:/[a-z]+)*", endpoint):
            raise ValueError("Endpoint API-Football non valido.")
        params = {key: value for key, value in params.items() if value is not None}
        result = []
        page = 1
        while True:
            with self._request_lock:
                if self.remaining == 0:
                    self.daily_exhausted=True
                    raise ApiFootballQuotaError("Quota giornaliera API-Football esaurita. Riprendi dopo il rinnovo della quota.","daily")
                if self.requests_made >= self.max_requests:
                    raise ApiFootballQuotaError("Limite richieste del singolo avvio API-Football raggiunto; la quota giornaliera può essere ancora disponibile.","run_limit")
                if self.rate_remaining == 0:
                    raise ApiFootballError("Limite al minuto API-Football raggiunto. Riprova pi? tardi.")
                delay = self.minimum_interval - (time.monotonic() - self._last_request_at)
                if delay > 0:
                    time.sleep(delay)
                self._last_request_at = time.monotonic()
                from app.services.api_football_quota_service import DailyQuotaExceeded
                try:
                    quota_day=self.quota.reserve()
                except DailyQuotaExceeded as error:
                    self.daily_exhausted=True
                    raise ApiFootballQuotaError(str(error),"daily") from None
                self.requests_made += 1
                try:
                    response = self.session.get(
                        f"{self.BASE_URL}/{endpoint}",
                        headers={"x-apisports-key": self.api_key},
                        params={**params, **({"page": page} if page > 1 else {})},
                        timeout=(10, 40),
                        allow_redirects=False,
                    )
                except requests.RequestException:
                    self.quota.observe(quota_day)
                    raise ApiFootballError("Connessione API-Football non riuscita.") from None
                self.remaining = self._quota(response.headers, "x-ratelimit-requests-remaining")
                self.rate_remaining = self._quota(response.headers, "x-ratelimit-remaining")
                self.quota.observe(quota_day,self._quota(response.headers,"x-ratelimit-requests-limit"),self.remaining)
                if response.status_code != 200:
                    raise ApiFootballError(f"API-Football HTTP {response.status_code}: accesso o quota non disponibili.")
                try:
                    payload = response.json()
                except ValueError:
                    raise ApiFootballError("Risposta API-Football non JSON.") from None
                if not isinstance(payload, dict):
                    raise ApiFootballError("Formato risposta API-Football non valido.")
                # Never echo provider errors: they can contain echoed credentials.
                if payload.get("errors"):
                    errors = payload["errors"]
                    if isinstance(errors, dict) and "season" in str(errors.get("plan", "")).lower():
                        raise ApiFootballError("Il piano API-Football non consente l'accesso alla stagione richiesta. Verifica le stagioni abilitate nel pannello del provider.")
                    raise ApiFootballError("API-Football ha rifiutato la richiesta: verifica piano, stagione, parametri e quota nel pannello del provider.")
                rows = payload.get("response")
                if object_response:
                    if not isinstance(rows, dict):
                        raise ApiFootballError("API-Football non ha restituito un oggetto di dati.")
                    return rows
                if not isinstance(rows, list):
                    raise ApiFootballError("API-Football non ha restituito una lista di dati.")
                result.extend(rows)
                paging = payload.get("paging") or {}
                total = int(paging.get("total") or 1)
                if page >= total:
                    return result
                if total > 1000:
                    raise ApiFootballError("Paginazione API-Football non valida.")
                page += 1

    @staticmethod
    def _quota(headers, name):
        value = next((v for k, v in headers.items() if k.lower() == name), None)
        try:
            return int(value) if value is not None else None
        except (ValueError, TypeError):
            return None
