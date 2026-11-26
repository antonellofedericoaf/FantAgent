"""Confirm current roster state from fresh, unambiguous official player IDs."""
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.season import football_season_from_date
from app.normalization.team_names import canonical_team_name


class ApiFootballRosterService:
    def __init__(self,engine=None):
        self.engine=engine or default_engine

    @staticmethod
    def plan(snapshots,teams,identities,season,now=None,expected_teams=20):
        now=now or datetime.now(timezone.utc)
        if season!=football_season_from_date(now.astimezone(ZoneInfo("Europe/Rome")).date()):
            raise ValueError("La conferma della rosa attiva richiede la stagione corrente.")
        if len(snapshots)!=expected_teams or len({r["payload"]["team"]["id"] for r in snapshots})!=expected_teams:
            raise ValueError("Servono tutte le rose ufficiali della stagione corrente.")
        local=defaultdict(set)
        for row in teams:local[canonical_team_name(row["name"])].add(row["id"])
        observed=defaultdict(list)
        for snapshot in snapshots:
            fetched=snapshot["fetched_at"]
            if fetched.tzinfo is None:fetched=fetched.replace(tzinfo=timezone.utc)
            if fetched<now-timedelta(hours=24) or fetched>now+timedelta(minutes=5):
                raise ValueError("Le rose devono essere fotografie recenti verificate.")
            raw=snapshot["payload"];clubs=local[canonical_team_name(raw["team"]["name"])]
            if len(clubs)!=1 or not raw.get("players"):
                raise ValueError("Squadra non univoca o rosa vuota.")
            club=next(iter(clubs))
            for player in raw["players"]:
                if player.get("id"):observed[int(player["id"])].append((club,snapshot))
        changes=[];unknown=[];ambiguous=[];protected=[]
        by_id={int(row["external_id"]):row for row in identities}
        for external,entries in observed.items():
            if len({club for club,_ in entries})!=1:
                ambiguous.append(external);continue
            player=by_id.get(external)
            if player is None:unknown.append(external);continue
            if player["status"] not in {"ACTIVE","INACTIVE"}:
                protected.append(external);continue
            team,snapshot=entries[0]
            if player["status"]=="ACTIVE" and player["team_id"]==team:continue
            changes.append({"season":season,"external":external,"player":player["id"],"old_team":player["team_id"],
                "new_team":team,"old_status":player["status"],"new_status":"ACTIVE", "key":snapshot["request_key"],"fetched":snapshot["fetched_at"]})
        return {"changes":changes,"unknown_player_ids":unknown,"ambiguous_player_ids":ambiguous,"protected_status_ids":protected}

    def reconcile(self,season,apply=False):
        with self.engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(90417234)"))
            snapshots=connection.execute(text("""SELECT d.payload,d.request_key,r.fetched_at FROM api_football_datasets d
              JOIN api_football_responses r ON r.request_key=d.request_key WHERE d.kind='squad'
              AND d.season=:season AND d.league_id=135 AND d.temporal_scope='current_snapshot' AND r.status='complete'"""),{"season":season}).mappings().all()
            teams=connection.execute(text("SELECT id,name FROM teams")).mappings().all()
            players=connection.execute(text("""SELECT p.id,p.team_id,p.status,x.external_id FROM players p
              JOIN player_external_identities x ON x.player_id=p.id AND x.source='api_football'""")).mappings().all()
            result=self.plan(snapshots,teams,players,season)
            if apply:
                for row in result["changes"]:
                    connection.execute(text("""INSERT INTO api_football_roster_changes(season,external_player_id,player_id,
                     old_team_id,new_team_id,old_status,new_status,snapshot_key,snapshot_fetched_at)
                     VALUES(:season,:external,:player,:old_team,:new_team,:old_status,:new_status,:key,:fetched)"""),row)
                    connection.execute(text("UPDATE players SET team_id=:new_team,status=:new_status WHERE id=:player"),row)
                    connection.execute(text("""UPDATE player_team_memberships SET is_active=FALSE,last_seen_on=CURRENT_DATE
                     WHERE player_id=:player AND source='api_football' AND team_id<>:new_team AND is_active IS TRUE"""),row)
                    connection.execute(text("""INSERT INTO player_team_memberships(player_id,team_id,source,first_seen_on,is_active,created_at)
                     SELECT :player,:new_team,'api_football',CURRENT_DATE,TRUE,NOW() WHERE NOT EXISTS(
                      SELECT 1 FROM player_team_memberships WHERE player_id=:player AND team_id=:new_team AND source='api_football' AND is_active IS TRUE)"""),row)
            return {**result,"applied":bool(apply),"changed":len(result["changes"]),"promoted":sum(r["old_status"]!="ACTIVE" for r in result["changes"]),
                    "moved":sum(r["old_team"]!=r["new_team"] for r in result["changes"])}
