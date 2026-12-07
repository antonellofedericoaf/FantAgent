from pathlib import Path
from typing import Literal
import requests
import json
import secrets
import time

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services.dashboard_service import DashboardService
from app.services.api_football_match_catalog_service import (
    ApiFootballMatchCatalogService,
)
from app.services.api_football_stats_service import (
    ApiFootballStatsService,
)
from app.services.serie_a_incremental_form_service import SerieAIncrementalFormService
from app.services.player_form_service import PlayerFormService
from app.services.season_catalog_service import SeasonCatalogService
from app.services.web_job_service import WebJobService
from app.services.transfer_service import TransferService
from app.services.tactical_role_service import TacticalRoleService
from app.services.other_match_source_service import OtherMatchSourceService
from app.services.fantacalcio_service import FantacalcioService
from app.services.fantacalcio_squad_service import FantacalcioSquadService
from app.services.auth_service import AuthService
from app.web.clerk_auth_routes import router as clerk_auth_router
from app.services.email_service import EmailService
from app.services.analytics_service import AnalyticsService
from app.services.import_scheduler import ImportScheduler
from app.services.response_cache import ResponseCache
from app.services.statistics_cache_service import StatisticsCacheService
from app.services.statistics_view_service import StatisticsViewService
from app.web.statistics_routes import router as statistics_router
from app.services.derived_result_service import DerivedResultService, SnapshotPending
from app.services.form_snapshot_service import FormSnapshotService
from app.services.derived_result_warmup_service import DerivedResultWarmupService
from app.services.result_page_service import result_page, parse_sort_rules, sort_rows
from app.services.entitlement_service import EntitlementService
from app.services.plan_access_service import PlanAccessService
from app.services.site_access_service import SiteAccessService
from app.services.guest_profile_service import GuestProfileService
from app.services.premium_trial_service import PremiumTrialService
from app.web.access_routes import router as access_router
from app.web.league_simulator_routes import router as league_simulator_router
from app.web.football_data_routes import router as football_data_router
from app.web.billing_routes import router as billing_router
from copy import deepcopy
from app.services.probable_lineup_consensus_service import (
    ProbableLineupConsensusService,
)
from app.web.fantacalcio_squad_routes import router as fantacalcio_squad_router
from app.web.external_player_history_routes import router as external_player_history_router


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="FantAgent API",
    version="0.3.0",
    description="Dashboard e API locale FantAgent.",
)
from app.web.plan_settings_routes import router as plan_settings_router
from app.web.import_automation_routes import router as import_automation_router
app.include_router(access_router)
from app.web.admin_user_routes import router as admin_user_router
app.include_router(admin_user_router)
app.include_router(league_simulator_router)
from app.web.managed_league_routes import router as managed_league_router
app.include_router(managed_league_router)
from app.web.t90_leagues_routes import router as t90_leagues_router,PROJECT_DIR as T90_LEAGUES_DIR
app.include_router(t90_leagues_router)
from app.web.t90_premier_league_routes import router as t90_premier_leagues_router
app.include_router(t90_premier_leagues_router)
app.mount("/T90Leagues/assets",StaticFiles(directory=T90_LEAGUES_DIR / "assets"),name="t90-leagues-assets")
from app.services.managed_league_maintenance import ManagedLeagueMaintenance
managed_league_maintenance=ManagedLeagueMaintenance()
app.include_router(import_automation_router)
app.include_router(statistics_router)
app.include_router(plan_settings_router)
app.include_router(clerk_auth_router)

@app.exception_handler(SnapshotPending)
async def snapshot_pending_handler(request, error):
    return JSONResponse({"detail": {"code": "snapshot_pending", "message": str(error)}},
                        status_code=202, headers={"Retry-After": "3"})


app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)


import_scheduler = ImportScheduler()
derived_warmup = DerivedResultWarmupService()


@app.on_event("startup")
def start_background_services():
    managed_league_maintenance.start()
    import_scheduler.start()
    derived_warmup.start()


@app.on_event("shutdown")
def stop_background_services():
    managed_league_maintenance.stop()
    import_scheduler.stop()
    derived_warmup.stop()


@app.middleware("http")
async def require_auth_for_private_api(request: Request, call_next):
    started = time.perf_counter()
    path = request.url.path
    analytics_session = request.cookies.get("fantagent_analytics") or secrets.token_urlsafe(24)
    public = (path in {"/api/health", "/api/plans"} or path.startswith("/api/auth/")
              or (path == "/api/billing/webhook" and request.method == "POST")
              or (path.startswith("/api/public/simulations/") and request.method in {"GET","HEAD"}))
    api_request = path.startswith("/api/")
    # An anonymous visitor never needs the external identity provider. Supplied
    # credentials are always checked, so suspended identities cannot become guests.
    has_clerk_credentials = bool(request.headers.get("authorization") or request.cookies.get("__session"))
    skip_identity = (not api_request or public or
                     (AuthService.provider() == "clerk" and not has_clerk_credentials))
    user = None
    try:
        if not skip_identity:
            user = await run_in_threadpool(AuthService().user_from_request, request)
        request.state.user = user
        if api_request and not public:
            config = await run_in_threadpool(SiteAccessService.get)
            request.state.access_config = config
            await run_in_threadpool(SiteAccessService.authorize, request, user, config)
            if not user:
                await run_in_threadpool(GuestProfileService.authorize_request, request, config)
            elif request.method not in {"GET", "HEAD", "OPTIONS"} and user["role"] != "admin":
                allowed_writes = {"/api/account/preferences", "/api/account/trial",
                                  "/api/analytics/pageview", "/api/billing/checkout", "/api/billing/portal"}
                if (user["plan"] not in {"pro", "premium"} and path not in allowed_writes
                        and not path.startswith(("/api/fantacalcio/squad/","/api/league-simulator/"))
                        and SiteAccessService.page_for_path(path)!="managed-leagues"):
                    raise HTTPException(403, "Il piano Basic è in sola lettura.")
        response = await call_next(request)
    except HTTPException as error:
        response = JSONResponse({"detail": error.detail}, status_code=error.status_code)
    AnalyticsService.record(user["id"] if user else None, analytics_session, path,
                           request.method, response.status_code, (time.perf_counter() - started) * 1000)
    if api_request or path == "/app":
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Vary"] = "Cookie, Authorization"
    new_guest_cookie = getattr(request.state, "new_guest_cookie", None)
    if new_guest_cookie:
        response.set_cookie(GuestProfileService.COOKIE, new_guest_cookie,
                            max_age=GuestProfileService.MAX_AGE, httponly=True,
                            samesite="lax", secure=request.url.scheme == "https")
    if not request.cookies.get("fantagent_analytics") and not path.startswith("/static/"):
        response.set_cookie("fantagent_analytics", analytics_session, httponly=True,
                            samesite="lax", max_age=90 * 86400, secure=request.url.scheme == "https")
    return response

dashboard = DashboardService()
jobs = WebJobService()
app.include_router(fantacalcio_squad_router)
app.include_router(external_player_history_router)
app.include_router(billing_router)
app.include_router(football_data_router)
from app.web.advanced_statistics_routes import router as advanced_statistics_router
app.include_router(advanced_statistics_router)
from app.web.vt90_routes import router as vt90_router
app.include_router(vt90_router)
from app.web.vt90_manual_routes import router as vt90_manual_router
app.include_router(vt90_manual_router)


class AuthRequest(BaseModel):
    email: str
    password: str
    display_name: str = ""


class PageviewRequest(BaseModel):
    view: str


class AdminUserUpdateRequest(BaseModel):
    plan: str | None = None
    role: str | None = None
    status: str | None = None
    revision: int | None = Field(default=None,ge=0)


class PreferencesRequest(BaseModel):
    workspace_name: str | None = None
    favorite_team: str | None = None


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    password: str


@app.post("/api/auth/register")
def auth_register(body: AuthRequest):
    AuthService.require_local()
    try:
        auth = AuthService()
        user = auth.register(body.email, body.password, body.display_name)
        token = auth.issue_token(user["id"], "email_verification", 24)
        delivery = EmailService().send(
            user["email"],
            "Attiva il tuo account FantAgent",
            f"Apri questo link per verificare l'account: http://127.0.0.1:8000/api/auth/verify?token={token}",
        )
        payload = {"user": user, "verification_required": True}
        if delivery["mode"] == "development_log":
            payload["development_verification_url"] = f"/api/auth/verify?token={token}"
        return JSONResponse(payload, status_code=202)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/auth/verify")
def auth_verify(token: str):
    AuthService.require_local()
    auth = AuthService()
    user_id = auth.consume_token(token, "email_verification")
    if not user_id:
        raise HTTPException(400, "Link di verifica non valido o scaduto.")
    auth.mark_verified(user_id)
    return {"ok": True, "message": "Email verificata. Ora puoi accedere."}


@app.post("/api/auth/forgot-password")
def auth_forgot_password(body: ForgotPasswordRequest):
    AuthService.require_local()
    from sqlalchemy import text
    from app.database.connection import engine
    auth = AuthService()
    with engine.begin() as connection:
        row = connection.execute(text("SELECT id, email FROM saas_users WHERE email = :email"), {"email": body.email.strip().lower()}).mappings().first()
    if row:
        token = auth.issue_token(row["id"], "password_reset", 1)
        EmailService().send(row["email"], "Recupera la password FantAgent", f"Link valido per un'ora: http://127.0.0.1:8000/?reset_token={token}")
    return {"ok": True, "message": "Se l'email esiste, riceverai le istruzioni per il recupero."}


@app.post("/api/auth/reset-password")
def auth_reset_password(body: ResetPasswordRequest):
    AuthService.require_local()
    auth = AuthService()
    user_id = auth.consume_token(body.token, "password_reset")
    if not user_id:
        raise HTTPException(400, "Token di recupero non valido o scaduto.")
    try:
        auth.reset_password(user_id, body.password)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return {"ok": True, "message": "Password aggiornata. Ora puoi accedere."}


@app.post("/api/auth/login")
def auth_login(body: AuthRequest):
    AuthService.require_local()
    try:
        user, token = AuthService().login(body.email, body.password)
        response = JSONResponse({"user": user})
        response.set_cookie(AuthService.COOKIE_NAME, token, httponly=True, samesite="lax", max_age=AuthService.SESSION_DAYS * 86400)
        return response
    except ValueError as error:
        raise HTTPException(401, str(error)) from error


@app.post("/api/auth/logout")
def auth_logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(AuthService.COOKIE_NAME)
    return response


@app.post("/api/analytics/pageview")
def analytics_pageview(body: PageviewRequest, request: Request):
    from app.services.site_access_service import PAGES, ADMIN_LABELS
    allowed = {key for key, _, _ in PAGES} | set(ADMIN_LABELS) | {"account-settings"}
    if body.view not in allowed:
        raise HTTPException(400, "Vista non valida.")
    AnalyticsService.record(
        (request.state.user or {}).get("id"),
        request.cookies.get("fantagent_analytics") or "unknown",
        "/view/" + body.view,
        "VIEW",
        200,
        0,
    )
    return {"ok": True}


@app.get("/api/admin/analytics")
def admin_analytics(days: int = Query(14, ge=1, le=90)):
    return AnalyticsService.summary(days)


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(user_id: int, body: AdminUserUpdateRequest, request: Request):
    from app.services.admin_user_service import AdminUserService
    values=body.model_dump(exclude_none=True)
    revision=values.pop("revision",None)
    return AdminUserService.update(user_id,request.state.user,values,revision)


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = AuthService().user_from_request(request)
    if not user:
        raise HTTPException(401, "Autenticazione richiesta.")
    return {"user": user}


class JobRequest(BaseModel):
    kind: str
    season: str = "2026-2027"
    team: str | None = None
    since: str | None = None
    team_limit: int | None = None
    event_limit: int | None = None
    player_limit: int | None = None
    retries: int | None = None
    delay: float | None = None
    team_delay: float | None = None


class ManualTacticalRoleRequest(BaseModel):
    player_id: int
    positions: list[str]


@app.get("/api/tactical-roles/options")
def tactical_role_options():
    return TacticalRoleService.ROLES


@app.get("/api/tactical-roles")
def tactical_roles():
    return TacticalRoleService().catalog()


@app.post("/api/tactical-roles/manual")
def save_manual_tactical_roles(body: ManualTacticalRoleRequest):
    try:
        return TacticalRoleService().save_manual(
            body.player_id, body.positions
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error



@app.post("/api/fantacalcio/import/quotations")
def import_fantacalcio_quotations(
    season: str = Query("2026-2027"),
):
    try:
        result = FantacalcioService().import_quotations(season)
        ResponseCache.clear_prefix("fantacalcio:")
        return result
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/fantacalcio/import/statistics")
def import_fantacalcio_statistics(
    season: str = Query("2026-2027"),
):
    try:
        result = FantacalcioService().import_statistics(season)
        ResponseCache.clear_prefix("fantacalcio:")
        return result
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/fantacalcio/quotations")
def fantacalcio_quotations(
    season: str | None = Query(None),
):
    key = "fantacalcio:quotations:" + str(season)
    cached = ResponseCache.get(key)
    return cached if cached is not None else ResponseCache.set(key, FantacalcioService().latest("quotations", season), 60)


@app.get("/api/fantacalcio/statistics")
def fantacalcio_statistics(
    season: str | None = Query(None),
):
    key = "fantacalcio:statistics:" + str(season)
    cached = ResponseCache.get(key)
    return cached if cached is not None else ResponseCache.set(key, FantacalcioService().latest("statistics", season), 60)


@app.get("/api/fantacalcio/imports")
def fantacalcio_imports(
    season: str | None = Query(None),
):
    return FantacalcioService().runs(season)


def _canonical_deals(season):
    return DerivedResultService.get_or_compute("deals-v2", {"season": season},
                         lambda: FantacalcioService().deals(season, limit=1000000), read_only=True)


def _canonical_form_rows(season):
    return DerivedResultService.get_or_compute("serie-a-form", dict(season=season, role=None, direction=None),
        lambda: FormSnapshotService().build(season, mode="season"), read_only=True)


@app.get("/api/fantacalcio/deals")
def fantacalcio_deals(request: Request, season: str = Query("2026-2027"), limit: int = Query(100, ge=1, le=1000)):
    canonical = _canonical_deals(season)
    visible = EntitlementService.preview(SiteAccessService.reader(request.state.user), canonical, "deals")
    visible["rows"] = visible["rows"][:limit]
    return visible


@app.get("/api/fantacalcio/insights")
def fantacalcio_insights(request: Request, season: str = Query("2026-2027")):
    from app.services.fantacalcio_insights_service import FantacalcioInsightsService
    from app.database.connection import engine
    canonical = _canonical_deals(season)
    kind = request.query_params.get("kind", "absolute")
    if kind not in {"absolute", "price", "trend"}:
        raise HTTPException(422, "Confronto non valido.")
    with engine.connect() as c:
        version = DerivedResultService._version(c)
    from app.analysis.voto_tattica90 import MODEL_VERSION
    key = "fantacalcio:insights:v3:343:"+season+":"+version+":"+MODEL_VERSION+":"+kind
    cached = ResponseCache.get(key)
    if cached is not None:
        return cached
    result = FantacalcioInsightsService().build(season, canonical["rows"])
    result = {k:v for k,v in result.items() if k not in {"absolute","price","trend"} or k == kind}
    result["definitions"] = {kind: result["definitions"][kind]}
    result["preview_limited"] = False
    return ResponseCache.set(key, result, 60)


@app.get("/api/fantacalcio/forecast-options")
def fantacalcio_forecast_options(request: Request, season: str = "2026-2027"):
    canonical = _canonical_deals(season)
    visible = EntitlementService.preview(SiteAccessService.reader(request.state.user), canonical, "deals")
    return {"rows":[{key:r.get(key) for key in ["external_player_id","player_name","team_code"]}
                    for r in visible["rows"]]}


@app.get("/api/fantacalcio/forecast/{external_player_id}")
def fantacalcio_forecast(request: Request, external_player_id: int, season: str = Query("2026-2027")):
    canonical = _canonical_deals(season)
    EntitlementService.require_preview_identity(SiteAccessService.reader(request.state.user), canonical["rows"],
                                               external_player_id, "deals", "external_player_id")
    try:
        return FantacalcioService().forecast(season, external_player_id, canonical=canonical)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error



@app.get("/api/probable-lineups")
def probable_lineups(request: Request, refresh: bool = Query(False)):
    if refresh and (request.state.user or {}).get("role") != "admin":
        raise HTTPException(403, "Aggiornamento riservato all'amministratore.")
    try:
        service = ProbableLineupConsensusService()
        canonical = service.refresh() if refresh else service.get_cached()
        from app.services.probable_absence_service import ProbableAbsenceService
        return ProbableAbsenceService.attach(EntitlementService.preview(SiteAccessService.reader(request.state.user), canonical, "probable_lineups", "fixtures"))
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(502, str(error)) from error


@app.post("/api/probable-lineups/refresh")
def refresh_probable_lineups():
    try:
        from app.services.probable_absence_service import ProbableAbsenceService
        return ProbableAbsenceService.attach(ProbableLineupConsensusService().refresh())
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(502, str(error)) from error


class CommandRequest(BaseModel):
    command: str
    arguments: str = ""


@app.get("/", include_in_schema=False)


def index():
    return FileResponse(STATIC_DIR / "landing.html")


@app.get("/app", include_in_schema=False)
def dashboard_app(request: Request):
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/account")
def account(request: Request):
    user = getattr(request.state, "user", None)
    config = getattr(request.state, "access_config", None) or SiteAccessService.get()
    access = SiteAccessService.snapshot(user, config)
    if not user:
        reader = SiteAccessService.reader(None)
        return {"user": {**reader, "display_name": "Ospite", "email": "", "plan": "guest"},
                "access": access, "guest_profiles": GuestProfileService.status(request, config),
                "entitlements": {"plan": "guest", "premium": False, "limits": EntitlementService.limits(),
                                 "analysis": {"used": 0, "limit": 0, "remaining": 0}, "squad_trials": {},
                                 "trial": PremiumTrialService.status(None, config)},
                "features": {"read_dashboard": True, "imports": False, "manual_edits": False,
                             "advanced_analysis": False, "saved_squads": False, "upgrade_url": "/?signup=1"}}
    premium = EntitlementService.is_premium(user)
    return {"user": user, "access": access, "entitlements": EntitlementService.account(user),
            "features": {"read_dashboard": True, "imports": user["role"] == "admin",
                         "manual_edits": user["role"] == "admin", "advanced_analysis": premium,
                         "upgrade_url": "/premium", "saved_squads": True}}


@app.put("/api/account/preferences")
def update_account_preferences(body: PreferencesRequest, request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "Autenticazione richiesta.")
    workspace = (body.workspace_name or "").strip()[:120] or None
    favorite_team = (body.favorite_team or "").strip()[:120] or None
    from sqlalchemy import text
    from app.database.connection import engine
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                UPDATE saas_users
                SET workspace_name = :workspace_name, favorite_team = :favorite_team
                WHERE id = :id
                RETURNING id, email, display_name, role, plan, workspace_name, favorite_team, created_at
            """),
            {"workspace_name": workspace, "favorite_team": favorite_team, "id": user["id"]},
        ).mappings().one()
    return {**dict(row), "created_at": row["created_at"].isoformat()}


@app.get("/api/admin/users")
def admin_users(request: Request):
    user = getattr(request.state, "user", None)
    if not user or user["role"] != "admin":
        raise HTTPException(403, "Accesso riservato agli amministratori.")
    from app.services.admin_user_service import AdminUserService
    return AdminUserService.list()


@app.get("/api/health")


def health():
    return {"status": "ok", "service": "fantagent"}


@app.get("/api/seasons")
def season_catalog(request: Request):
    rows = SeasonCatalogService().list()
    return rows if request.state.user else [row for row in rows if row["is_current"]]

@app.get("/api/overview")


def overview(season: str = "2026-2027"):
    return dashboard.overview(season=season)


@app.get("/api/teams")


def teams(season: str = "2026-2027"):
    return dashboard.teams(season=season)


@app.get("/api/teams/{team_name}")


def team(team_name: str, season: str = "2026-2027"):
    try:
        return dashboard.team(team_name, season=season)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/teams/{team_name}/analysis")


def analysis(request: Request, team_name: str, season: str = "2026-2027", competition: str | None = None):
    user = request.state.user
    usage = EntitlementService.consume_analysis(user)
    try:
        canonical = DerivedResultService.get_or_compute("analysis", {
            "team": team_name, "season": season, "competition": competition,
        }, lambda: dashboard.analysis(team_name, season=season, competition=competition), read_only=True)
        calculation = DerivedResultService.metadata()
        result = deepcopy(canonical)
        result["calculation"] = calculation
        result["entitlement_usage"] = usage
        from app.services.lineup_crosscheck_service import LineupCrosscheckService
        result["editorial_crosscheck"] = LineupCrosscheckService.compare(result, ProbableLineupConsensusService().get_cached())
        return result
    except ValueError as error:
        EntitlementService.refund_analysis(user, usage)
        raise HTTPException(400, str(error)) from error
    except Exception:
        EntitlementService.refund_analysis(user, usage)
        raise


@app.get("/api/teams/{team_name}/summary")


def team_summary(
    team_name: str,
    season: str | None = None,
    player: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    scope: str = "club",
    from_date: str | None = None,
    to_date: str | None = None,
    sort_by: str = "minutes",
    position: str | None = None,
    competition: str | None = None,
):
    try:
        return dashboard.summary(
            team_name=team_name,
            season=season,
            player_name=player,
            friendlies_only=friendlies_only,
            official_only=official_only,
            scope=scope,
            from_date=from_date,
            to_date=to_date,
            competition=competition,
            sort_by=sort_by,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/teams/{team_name}/matches")


def team_matches(
    team_name: str,
    season: str | None = None,
    player: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    scope: str = "club",
    from_date: str | None = None,
    to_date: str | None = None,
    sort_by: str = "date",
    order: str = "desc",
):
    try:
        return dashboard.matches(
            team_name=team_name,
            season=season,
            player_name=player,
            friendlies_only=friendlies_only,
            official_only=official_only,
            scope=scope,
            from_date=from_date,
            to_date=to_date,
            sort_by=sort_by,
            order=order,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/leagues/{league_name}/summary")


def league_summary(
    league_name: str, season: str | None = None, player: str | None = None,
    friendlies_only: bool = False, official_only: bool = False,
    competition: str | None = None, scope: str = "club", from_date: str | None = None,
    to_date: str | None = None, sort_by: str = "minutes", position: str | None = None,
    page: int | None = Query(None, ge=1), page_size: int = Query(40, ge=30, le=40),
    sort_rules: str | None = Query(None, max_length=3000),
):
    try:
        params = dict(league=league_name, season=season, player_name=player,
                      friendlies_only=friendlies_only, official_only=official_only,
                      competition=competition, scope=scope, from_date=from_date,
                      to_date=to_date, sort_by=sort_by, position=position)
        allowed = {"minutes_coverage", "average_minutes", "starter_percentage", "rating",
                   "minutes", "appearances", "starts", "position", "goals", "penalty_goals",
                   "saves", "missed_matches", "player", "average_rating", "vt90", "vt90_calibrated"}
        rules = parse_sort_rules(sort_rules, allowed) if sort_rules else None
        canonical_params={**params,'sort_by':'minutes'}
        rows = StatisticsViewService.summary(canonical_params)
        rows = sort_rows(rows,rules or [{'field':sort_by,'order':'desc'}])
        return result_page(rows, page, page_size)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/teams/{team_name}/season-matches")


def team_season_matches(
    team_name: str,
    season: str | None = None,
    scope: str = "club",
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
):
    return dashboard.season_matches(
        team_name,
        season=season,
        scope=scope,
        competition=competition,
        friendlies_only=friendlies_only,
        official_only=official_only,
    )


@app.get("/api/teams/{team_name}/fixtures")


def team_fixtures(
    team_name: str,
    season: str | None = None,
    scope: str = "club",
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
):
    return dashboard.fixtures(
        team_name,
        season=season,
        scope=scope,
        competition=competition,
        friendlies_only=friendlies_only,
        official_only=official_only,
    )

@app.get("/api/matches/{match_id}")


def match_detail(match_id: int):
    try:
        return dashboard.match_detail(match_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/players/{player_id}")


def player(
    player_id: int,
    season: str | None = None,
    team: str | None = None,
    competition: str | None = None,
):
    try:
        return dashboard.player(
            player_id,
            season=season,
            team_name=team,
            competition=competition,
        )
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/api-football/matches")


def api_football_matches(
    team: str | None = None,
    season: str = "2026-2027",
    with_stats_only: bool = False,
    limit: int = Query(100, ge=1, le=500),
):
    return ApiFootballMatchCatalogService().list(
        team_name=team,
        season=season,
        with_stats_only=with_stats_only,
        limit=limit,
    )


@app.get("/api/api-football/stats")


def api_football_stats(
    team: str,
    season: str = "2026-2027",
    match_id: int | None = None,
    player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    player_id: int | None = None,
    sort_by: str = "rating",
    order: str = "desc",
    limit: int = Query(100, ge=1, le=5000),
):
    try:
        if match_id is None and player_id is None:
            rows=StatisticsViewService.advanced(season,team,False,competition,friendlies_only,official_only)
            return StatisticsViewService.select(rows,player_name,sort_by,order,limit)
        key = f"stats:{team}:{season}:{match_id}:{player_name}:{competition}:{friendlies_only}:{official_only}:{player_id}:{sort_by}:{order}:{limit}"
        cached = ResponseCache.get(key)
        if cached is not None:
            return cached
        result = ApiFootballStatsService().list(team_name=team, season=season, match_id=match_id, player_name=player_name, player_id=player_id, competition=competition, friendlies_only=friendlies_only, official_only=official_only, sort_by=sort_by, order=order, limit=limit)
        return ResponseCache.set(key, result, 45)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/api-football/stats/aggregate")


def api_football_stats_aggregate(
    team: str,
    season: str = "2026-2027",
    player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    player_id: int | None = None,
    sort_by: str = "rating",
    order: str = "desc",
):
    try:
        if player_id is None:
            rows=StatisticsViewService.advanced(season,team,True,competition,friendlies_only,official_only)
            return StatisticsViewService.select(rows,player_name,sort_by,order)
        key = f"stats-aggregate:{team}:{season}:{player_name}:{competition}:{friendlies_only}:{official_only}:{player_id}:{sort_by}:{order}"
        cached = ResponseCache.get(key)
        if cached is not None:
            return cached
        result = ApiFootballStatsService().aggregate(team_name=team, season=season, player_name=player_name, player_id=player_id, competition=competition, friendlies_only=friendlies_only, official_only=official_only, sort_by=sort_by, order=order)
        return ResponseCache.set(key, result, 45)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/jobs")


def job_list():
    return jobs.list()


@app.post("/api/jobs", status_code=202)
def job_start(request: JobRequest):
    try:
        return jobs.start(
            request.kind,
            request.season,
            team=request.team,
            since=request.since,
            team_limit=request.team_limit,
            event_limit=request.event_limit,
            player_limit=request.player_limit,
            retries=request.retries,
            delay=request.delay,
            team_delay=request.team_delay,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/jobs/{job_id}")


def job_detail(job_id: str):
    try:
        return jobs.get(job_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str):
    try:
        return jobs.cancel(job_id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/jobs/cancel-all")
def job_cancel_all():
    return jobs.cancel_all_imports()


@app.get("/api/commands")


def command_catalog():
    return jobs.catalog()


@app.post("/api/commands", status_code=202)
def command_start(request: CommandRequest):
    try:
        return jobs.start_command(
            request.command,
            request.arguments,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error



@app.get("/api/leagues/serie-a/api-football/aggregate")
def league_api_football_aggregate(
    season: str = "2026-2027", player_name: str | None = None,
    competition: str | None = None, friendlies_only: bool = False,
    official_only: bool = False, sort_by: str = "rating", order: str = "desc",
    page: int | None = Query(None, ge=1), page_size: int = Query(40, ge=30, le=40),
    position: str | None = None,
):
    try:
        params = dict(season=season, player_name=player_name, competition=competition,
                      friendlies_only=friendlies_only, official_only=official_only,
                      sort_by=sort_by, order=order)
        rows=StatisticsViewService.advanced(season,None,True,competition,friendlies_only,official_only)
        rows=StatisticsViewService.select(rows,player_name,sort_by,order)
        return result_page(rows, page, page_size, position=position)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/leagues/serie-a/api-football/stats")
def league_api_football_stats(
    season: str = "2026-2027", player_name: str | None = None,
    competition: str | None = None, friendlies_only: bool = False,
    official_only: bool = False, sort_by: str = "date", order: str = "desc",
    limit: int = Query(5000, ge=1, le=5000), page: int | None = Query(None, ge=1),
    page_size: int = Query(40, ge=30, le=40), position: str | None = None,
):
    try:
        params = dict(season=season, player_name=player_name, competition=competition,
                      friendlies_only=friendlies_only, official_only=official_only,
                      sort_by=sort_by, order=order, limit=1000000 if page else limit)
        rows=StatisticsViewService.advanced(season,None,False,competition,friendlies_only,official_only)
        rows=StatisticsViewService.select(rows,player_name,sort_by,order,None if page else limit)
        return result_page(rows, page, page_size, position=position, played_only=True)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


def _filter_form(rows, role, direction, query, sample, form_state=None):
    if direction not in {None, "rising", "falling", "stable", "insufficient_data"} or sample not in {"all", "ranked", "substitutes", "unavailable"}:
        raise ValueError("Filtri Forma non validi.")
    if form_state not in {None,'TOP IN FIRE','IN ASCESA','IN CALO','STABILE','SENZA CONFRONTO','DA VERIFICARE'}:
        raise ValueError('Stato IFF non valido.')
    return [r for r in rows if (not role or r.get("role")==role)
        and (not form_state or r.get('form_state')==form_state)
        and (not direction or r.get("trend")==direction)
        and (not query or query.casefold() in r.get("player", "").casefold())
        and (sample=="all" or sample=="ranked" and r.get("form_score") is not None
             or sample=="substitutes" and r.get("minutes", 0)>0 and (r.get("starter_percentage") or 0)<50
             or sample=="unavailable" and r.get("availability_status")=="unavailable")]


@app.get("/api/player-form")
def player_form(
    request: Request,
    season: str = "2026-2027", role: str | None = None,
    window: int = Query(FormSnapshotService.DEFAULT_RECENT_WINDOW, ge=1, le=30), trend: str | None = None,
    page: int | None = Query(None, ge=1), page_size: int = Query(40, ge=30, le=40),
    sort_by: str | None = None, order: Literal["asc", "desc"] = "desc",
    player_name: str | None = Query(None, max_length=100), sample: str = "all",
    form_state: str | None = Query(None, max_length=30),
    competitions: Literal["all", "official", "serie-a"] = "all",
):
    try:
        if role and role not in PlayerFormService.WEIGHTS:
            raise ValueError("Ruolo non valido.")
        params = dict(season=season, role=None, window=window, trend=None, competitions=competitions)
        rows = DerivedResultService.get_or_compute("player-form-v2-sources", params,
                                       lambda: FormSnapshotService().build(season, window=window, competitions=competitions), read_only=True)
        calculation = DerivedResultService.metadata()
        canonical = rows if EntitlementService.is_premium(request.state.user) else _canonical_form_rows(season)
        rows, entitlement = PlanAccessService.restrict_form(SiteAccessService.reader(request.state.user), rows, canonical)
        from collections import Counter
        trend_counts = dict(Counter(r.get('trend') for r in _filter_form(rows, role, None, player_name, sample, form_state)))
        rows = _filter_form(rows, role, trend, player_name, sample, form_state)
        if sort_by:
            allowed = set().union(*(row.keys() for row in rows)) if rows else {sort_by}
            rules = parse_sort_rules(json.dumps([{"field":sort_by,"order":order}]), allowed)
            rows = sort_rows(rows, rules)
        result = result_page(rows, page, page_size)
        if isinstance(result, dict):
            result["entitlement"] = entitlement
            result["calculation"] = calculation
            result["trend_counts"] = trend_counts
            result["model"] = FormSnapshotService.model_metadata()
        return result
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

@app.get("/api/player-form/serie-a")
def serie_a_incremental_form(
    request: Request,
    season: str = "2026-2027", role: str | None = None, direction: str | None = None,
    page: int | None = Query(None, ge=1), page_size: int = Query(40, ge=30, le=40),
    sort_by: str | None = None, order: Literal["asc", "desc"] = "desc",
    player_name: str | None = Query(None, max_length=100), sample: str = "all",
    form_state: str | None = Query(None, max_length=30),
):
    try:
        if role and role not in PlayerFormService.WEIGHTS:
            raise ValueError("Ruolo non valido.")
        params = dict(season=season, role=None, direction=None)
        rows = DerivedResultService.get_or_compute("serie-a-form", params,
                              lambda: FormSnapshotService().build(season, mode="season"), read_only=True)
        calculation = DerivedResultService.metadata()
        canonical = rows if EntitlementService.is_premium(request.state.user) else _canonical_form_rows(season)
        rows, entitlement = PlanAccessService.restrict_form(SiteAccessService.reader(request.state.user), rows, canonical)
        from collections import Counter
        trend_counts = dict(Counter(r.get('trend') for r in _filter_form(rows, role, None, player_name, sample, form_state)))
        rows = _filter_form(rows, role, direction, player_name, sample, form_state)
        if sort_by:
            allowed = set().union(*(row.keys() for row in rows)) if rows else {sort_by}
            allowed.update("qa_scenarios."+scenario[0]+".change" for scenario in SerieAIncrementalFormService.QA_SCENARIOS)
            rules = parse_sort_rules(json.dumps([{"field":sort_by,"order":order}]), allowed)
            rows = sort_rows(rows, rules)
        result = result_page(rows, page, page_size)
        if isinstance(result, dict):
            result["entitlement"] = entitlement
            result["calculation"] = calculation
            result["trend_counts"] = trend_counts
            result["model"] = FormSnapshotService.model_metadata()
        return result
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


class OtherMatchSourceRequest(BaseModel):
    match_id: int
    source_name: str
    source_url: str
    source_title: str | None = None
    evidence_text: str | None = None
    extracted_data: dict = {}
    confidence: float | None = None
    verification_status: str = "draft"
    notes: str | None = None


@app.get("/api/transfers")
def transfers(limit: int = Query(500, ge=1, le=2000)):
    return TransferService().list(limit=limit)

@app.get("/api/other-sources")
def other_sources(team: str, season: str):
    return OtherMatchSourceService().list(team, season)


@app.post("/api/other-sources")
def save_other_source(request: OtherMatchSourceRequest):
    try:
        return OtherMatchSourceService().save(
            request.model_dump()
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/other-sources/{source_id}/promote")
def promote_other_source(source_id: int):
    try:
        return OtherMatchSourceService().promote(source_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/other-sources/aggregate")
def other_sources_aggregate(team: str, season: str):
    return OtherMatchSourceService().aggregate(team, season)
