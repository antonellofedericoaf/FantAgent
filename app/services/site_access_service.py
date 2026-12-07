"""Page policy shared by the API and dashboard. Anonymous access is read-only."""
import json
import re
from datetime import date
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine
from app.normalization.season import football_season_from_date

PAGES = (
    ("current-season", "Stagione in corso", True),
    ("league-simulator", "Simulatore lega VT90", True),
    ("managed-leagues", "Le mie leghe", False),
    ("teams", "Squadre", True),
    ("statistics", "Statistiche", True),
    ("analysis", "Analisi Tattica90", False),
    ("probable-lineups", "Probabili formazioni", True),
    ("fantacalcio", "Tattica Listone", True),
    ("player-form", "Forma calciatori", True),
    ("transfers", "Trasferimenti", True),
    ("vt90", "Voti Tattica 90", True),
    ("player-profile", "Dettagli calciatore", True),
    ("player-form-season", "Forma calciatori · rendimento stagionale", True),
    ("fantacalcio-quotations", "Tattica Listone · quotazioni", True),
    ("fantacalcio-statistics", "Tattica Listone · statistiche", True),
    ("fantacalcio-deals", "Tattica Listone · affari e plusvalenze", True),
    ("fantacalcio-elevens", "Undici · migliori e peggiori assoluti VT90", True),
    ("fantacalcio-elevens-price", "Undici · resa rispetto al prezzo", True),
    ("fantacalcio-elevens-trend", "Undici · andamento dei voti", True),
    ("fantacalcio-forecast", "Tattica Listone · previsione calciatore", True),
    ("fantacalcio-squad", "Tattica Listone · crea e valuta rosa", False),
)
ADMIN_VIEWS = {"overview", "imports", "tactical-roles", "tools", "admin-users",
               "admin-analytics", "vt90-review", "vt90-publication", "football-data"}
ADMIN_LABELS = {"overview": "Panoramica", "imports": "Importazioni",
                "vt90-review": "Revisione VT90", "vt90-publication": "Pubblicazione VT90", "admin-analytics": "Analytics",
                "admin-users": "Utenti", "tools": "Strumenti amministrativi",
                "football-data": "Dati completi"}
AUDIENCES = {"guest", "basic", "premium"}
PARENTS = {key: "fantacalcio" for key, _, _ in PAGES if key.startswith("fantacalcio-")}
PARENTS["player-form-season"] = "player-form"


class SiteAccessService:
    @staticmethod
    def current_season():
        return football_season_from_date(date.today())

    @staticmethod
    def defaults():
        return {key: {"guest": key in {"current-season", "player-profile", "league-simulator", "fantacalcio", "fantacalcio-elevens"},
                      "basic": key not in {"fantacalcio-elevens-price", "fantacalcio-elevens-trend"},
                      "premium": key not in {"fantacalcio-elevens-price", "fantacalcio-elevens-trend"}} for key, _, _ in PAGES}

    @classmethod
    def get(cls):
        with engine.connect() as c:
            row = c.execute(text("SELECT * FROM site_access_settings WHERE id=1")).mappings().one()
        pages = cls.defaults()
        for key, permissions in row["pages"].items():
            if key in pages:
                pages[key].update({k: v for k, v in permissions.items() if k in AUDIENCES and type(v) is bool})
        pages["analysis"]["guest"] = False
        return {"revision": row["revision"], "pages": pages,
                "guest_profile_limit": row["guest_profile_limit"],
                "trial_enabled": row["trial_enabled"], "trial_days": row["trial_days"],
                "catalogue": [{"key": k, "label": label, "guest_available": available}
                              for k, label, available in PAGES] +
                             [{"key": k, "label": label, "admin_only": True, "guest_available": False}
                              for k, label in ADMIN_LABELS.items()]}

    @classmethod
    def update(cls, payload, user):
        if not user or user.get("role") != "admin":
            raise HTTPException(403, "Accesso riservato agli amministratori.")
        pages = payload.get("pages")
        if not isinstance(pages, dict) or set(pages) != set(cls.defaults()):
            raise HTTPException(422, "Indica i permessi di tutte le pagine.")
        for key, _, guest_available in PAGES:
            row = pages[key]
            if not isinstance(row, dict) or set(row) != AUDIENCES or any(type(v) is not bool for v in row.values()):
                raise HTTPException(422, "I permessi devono essere valori sì/no per Ospite, Basic e Premium.")
            if row["guest"] and not guest_available:
                raise HTTPException(422, "Le analisi personali richiedono un account.")
        if type(payload.get("guest_profile_limit")) is not int or not 0 <= payload["guest_profile_limit"] <= 20:
            raise HTTPException(422, "Il limite ospiti deve essere tra 0 e 20 profili.")
        if type(payload.get("trial_days")) is not int or not 1 <= payload["trial_days"] <= 90:
            raise HTTPException(422, "La prova deve durare da 1 a 90 giorni.")
        if type(payload.get("trial_enabled")) is not bool or type(payload.get("revision")) is not int:
            raise HTTPException(422, "Impostazioni non valide.")
        with engine.begin() as c:
            revision = c.execute(text("""UPDATE site_access_settings SET pages=CAST(:pages AS jsonb),
                guest_profile_limit=:cap,trial_enabled=:enabled,trial_days=:days,
                revision=revision+1,updated_at=CURRENT_TIMESTAMP,updated_by=:user
                WHERE id=1 AND revision=:revision RETURNING revision"""),
                {"pages": json.dumps(pages), "cap": payload["guest_profile_limit"],
                 "enabled": payload["trial_enabled"], "days": payload["trial_days"],
                 "revision": payload["revision"], "user": user["id"]}).scalar()
            if revision is None:
                raise HTTPException(409, "Le impostazioni sono state modificate. Ricarica il pannello prima di salvare.")
        return cls.get()

    @staticmethod
    def audience(user):
        if not user:
            return "guest"
        return "premium" if user.get("role") == "admin" or user.get("plan") in {"pro", "premium"} else "basic"

    @classmethod
    def snapshot(cls, user, config=None):
        config = config or cls.get()
        audience = cls.audience(user)
        allowed = [key for key, row in config["pages"].items()
                   if (user and user.get("role") == "admin") or (row[audience] and
                       (key not in PARENTS or config["pages"][PARENTS[key]][audience]))]
        if user and user.get("role") == "admin":
            allowed += list(ADMIN_LABELS)
        return {"audience": audience, "allowed_pages": allowed,
                "guest_profile_limit": config["guest_profile_limit"],
                "current_season": cls.current_season(), "trial_enabled": config["trial_enabled"],
                "trial_days": config["trial_days"], "revision": config["revision"]}

    @staticmethod
    def reader(user):
        # Only use for read-only routes already authorized by the page policy.
        return user or {"id": None, "role": "guest", "status": "active", "plan": "basic"}

    @staticmethod
    def blocked(user, page=None):
        if not user:
            return HTTPException(401, {"code": "registration_required", "page": page,
                "message": "Registrati gratuitamente o accedi per continuare.",
                "signup_url": "/?signup=1", "login_url": "/?login=1"})
        return HTTPException(403, {"code": "page_access_denied", "page": page,
            "message": "Questa pagina non è inclusa nel tuo piano.", "upgrade_url": "/premium"})

    @staticmethod
    def page_for_path(path):
        if path.startswith("/api/leagues/competitions/"):
            return "managed-leagues"
        if path == "/api/leagues" or (path.startswith("/api/leagues/") and not path.endswith("/summary") and not path.startswith("/api/leagues/serie-a/api-football/")):
            return "managed-leagues"
        if path.startswith("/api/official-vt90/"):
            return "vt90"
        if path.startswith("/api/league-simulator/"):
            return "league-simulator"
        if path == "/api/football/season":
            return "current-season"
        if path.startswith("/api/football/teams"):
            return "teams"
        if path in {"/api/football/catalog", "/api/football/data"}:
            return "football-data"
        if re.match(r"^/api/(?:football/)?players/\d+(?:/|$)", path) or path.startswith("/api/football/advanced/"):
            return "player-profile"
        if re.match(r"^/api/vt90/players/\d+/matches/\d+$", path):
            return "player-profile"
        if path.startswith("/api/vt90/"):
            return "vt90"
        if path.startswith("/api/player-form/serie-a"):
            return "player-form-season"
        if path.startswith("/api/player-form"):
            return "player-form"
        if path.startswith("/api/probable-lineups"):
            return "probable-lineups"
        if path.startswith("/api/fantacalcio/"):
            part = path.removeprefix("/api/fantacalcio/").split("/")[0]
            return {"quotations":"fantacalcio-quotations", "statistics":"fantacalcio-statistics",
                    "deals":"fantacalcio-deals", "insights":"fantacalcio-elevens",
                    "forecast":"fantacalcio-forecast", "forecast-options":"fantacalcio-forecast", "squad":"fantacalcio-squad"}.get(part,"fantacalcio")
        if path.startswith("/api/transfers"):
            return "transfers"
        if re.match(r"^/api/teams/[^/]+/analysis$", path):
            return "analysis"
        if path.startswith(("/api/statistics/", "/api/api-football/", "/api/leagues/", "/api/matches/", "/api/teams/")):
            return "statistics"
        return None

    @classmethod
    def authorize(cls, request, user, config):
        path, method = request.url.path, request.method
        if user and user.get("status", "active") != "active":
            raise HTTPException(403, "Account sospeso.")
        if user and user.get("role") == "admin":
            return
        season = request.query_params.get("season")
        if not user and season and season != cls.current_season():
            raise cls.blocked(user)
        if method in {"GET", "HEAD"} and path in {"/api/account", "/api/access", "/api/seasons", "/api/teams"}:
            return
        if path == "/api/analytics/pageview" and method == "POST":
            return
        if path.startswith(("/api/admin/", "/api/jobs", "/api/commands", "/api/overview",
                            "/api/tactical-roles", "/api/other-sources", "/api/vt90/manual",
                            "/api/vt90/drafts", "/api/vt90/review", "/api/fantacalcio/import",
                            "/api/players/external-history/import", "/api/football/catalog", "/api/football/data")) or path == "/api/probable-lineups/refresh":
            raise HTTPException(403 if user else 401, "Funzione riservata agli amministratori.")
        page = cls.page_for_path(path)
        if path == "/api/fantacalcio/insights":
            kind = request.query_params.get("kind", "absolute")
            page = {"absolute":"fantacalcio-elevens", "price":"fantacalcio-elevens-price",
                    "trend":"fantacalcio-elevens-trend"}.get(kind, "fantacalcio-elevens")
        if page and (not config["pages"][page][cls.audience(user)] or
                     page in PARENTS and not config["pages"][PARENTS[page]][cls.audience(user)]):
            raise cls.blocked(user, page)
        if not user:
            if method == "POST" and page == "league-simulator" and re.fullmatch(
                    r"/api/league-simulator/(?:upload|[a-zA-Z0-9_-]{32}/(?:prepare|calculate|card|share|image-review|bonus-hints|detect-round))", path):
                request.state.guest_authorized = True
                return
            if method not in {"GET", "HEAD"} or not page:
                raise cls.blocked(user, page)
            if path.startswith("/api/fantacalcio/squad/") or path == "/api/vt90/export":
                raise cls.blocked(user, page)
            season = request.query_params.get("season")
            if season and season != cls.current_season():
                raise cls.blocked(user, page)
            request.state.guest_authorized = True
