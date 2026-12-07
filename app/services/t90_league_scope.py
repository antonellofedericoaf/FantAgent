"""Request-local league storage. Shared accounts; independent Premier game relations."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import re
from sqlalchemy import text
from fastapi import HTTPException


@dataclass(frozen=True)
class LeagueScope:
    league_id: int = 39
    schema: str = "t90_premier_game"
    shared_schema: str = "public"

    def __post_init__(self):
        if self.league_id != 39 or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,62}",v) for v in (self.schema,self.shared_schema)):
            raise ValueError("Ambito lega non valido.")


current_scope = ContextVar("t90_league_scope", default=None)


def competition_id():
    return current_scope.get().league_id if current_scope.get() else 135


class ScopedConnection:
    def __init__(self, connection, scope):
        self.raw, self.scope, self.transaction = connection, scope, None

    def ensure(self):
        if self.transaction is None or self.raw.get_transaction() is not self.transaction:
            self.raw.exec_driver_sql('SET LOCAL search_path TO "'+self.scope.schema+'","'+self.scope.shared_schema+'"')
            self.transaction = self.raw.get_transaction()

    def execute(self, *args, **kwargs):
        self.ensure()
        return self.raw.execute(*args, **kwargs)

    def exec_driver_sql(self, *args, **kwargs):
        self.ensure()
        return self.raw.exec_driver_sql(*args, **kwargs)

    def __getattr__(self, key):
        return getattr(self.raw, key)


class LeagueEngine:
    def __init__(self, engine):
        self.raw = engine

    @contextmanager
    def connect(self):
        with self.raw.connect() as c:
            scope = current_scope.get()
            yield ScopedConnection(c,scope) if scope else c

    @contextmanager
    def begin(self):
        with self.raw.begin() as c:
            scope = current_scope.get()
            yield ScopedConnection(c,scope) if scope else c

    def __getattr__(self,key):
        return getattr(self.raw,key)


def require_scope_storage(c, scope):
    # Fail closed rather than falling through to Serie A if a relation is absent.
    required = ("leagues","league_members","league_seasons","league_teams","league_rosters",
        "league_team_claims","league_competitions","league_rounds","league_matches","league_lineups",
        "league_lineup_history","league_results","league_result_history","league_roster_imports",
        "league_trades","league_market_logs","league_credit_ledger","vt90_publications",
        "league_team_invitations","league_listone_changes","league_listone_requests","league_listone_fixture_windows",
        "players","teams","matches","api_football_datasets","fantacalcio_quotation_snapshots","fantacalcio_import_runs")
    valid=c.execute(text("""SELECT bool_and(to_regclass(:schema||'.'||name) IS NOT NULL)
        FROM unnest(CAST(:names AS text[])) AS name"""),{"schema":scope.schema,"names":list(required)}).scalar()
    if not valid:
        raise HTTPException(503,"Archivio leghe Premier non pronto.")
