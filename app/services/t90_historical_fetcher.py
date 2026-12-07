"""Explicit, resumable initial-price history import. Does not write legacy football tables."""
import json
from datetime import date
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.services.t90_initial_inputs import local_prior_inputs


class T90HistoricalFetcher:
    def __init__(self,targets,year,engine=None,client=None,complete_player_year=False):
        self.engine=engine or default_engine
        self.client=client or ApiFootballClient(max_requests=1000,minimum_interval=.4)
        self.year=year
        self.complete_player_year=complete_player_year
        self.inputs=local_prior_inputs(targets,year,self.engine)
        self.metadata=dict(self.inputs["league_meta"])
        self.team_games=dict(self.inputs["team_games"])

    def league(self,lid,with_standings=False):
        if lid not in self.metadata:
            data=self.client.get("leagues",id=lid,season=self.year)
            matches=[r for r in data if r.get("league",{}).get("id")==lid]
            if len(matches)!=1:raise ApiFootballError("Copertura storico campionato non univoca.")
            self.metadata[lid]=matches[0]
        meta=self.metadata[lid]
        if with_standings and "standings_snapshot" not in meta:
            out=self.client.get("standings",league=lid,season=self.year)
            meta={**meta,"standings_snapshot":out}
            self.metadata[lid]=meta
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO t90_historical_leagues(league_id,season_year,payload)
                VALUES(:lid,:year,CAST(:payload AS jsonb)) ON CONFLICT(league_id,season_year)
                DO UPDATE SET payload=EXCLUDED.payload,fetched_at=now()"""),
                {"lid":lid,"year":self.year,"payload":json.dumps(meta)})
        return meta

    def import_player(self,target):
        pid=target["api_player_id"]
        if pid is None:return "identity_missing"
        if pid in self.inputs["cached_ids"] and (not self.complete_player_year or pid in self.inputs.get("cached_complete_ids",set())):return "cached"
        history=self.inputs["histories"].get(pid,[])
        # Reuse known prior league data; people without a local season get one exact-ID query.
        scope="available_local_spells"
        if self.complete_player_year or not history:
            rows=self.client.get("players",id=pid,season=self.year)
            scope="full_player_year"
            if any(r.get("player",{}).get("id")!=pid for r in rows):
                raise ApiFootballError("Identità nella risposta storica non valida.")
            history=[st for r in rows for st in r.get("statistics",[])]
        accepted=[];team_games={}
        for st in history:
            lid=st.get("league",{}).get("id");tid=st.get("team",{}).get("id")
            if not lid or not tid or st.get("league",{}).get("season")!=self.year:continue
            meta=self.league(lid)
            seasons=[r for r in meta.get("seasons",[]) if r.get("year")==self.year]
            if len(seasons)!=1 or meta.get("league",{}).get("type")!="League":continue
            # Completed calendar-year leagues are valid; no relabelling or future season totals.
            if not seasons[0].get("end") or seasons[0]["end"][:10]>=target["cutoff"]:continue
            if (meta.get("country") or {}).get("name")=="World":continue
            if (seasons[0].get("coverage") or {}).get("players") is not True:continue
            if (st.get("games") or {}).get("minutes") is None:continue
            accepted.append({"statistics":st})
            key=lid,tid
            if key not in self.team_games:
                totals=self.client.get_object("teams/statistics",league=lid,season=self.year,team=tid)
                played=((totals.get("fixtures") or {}).get("played") or {}).get("total")
                if isinstance(played,int) and played>0:self.team_games[key]=played
            if key in self.team_games:team_games[str(lid)+":"+str(tid)]=self.team_games[key]
        periods=self.inputs["injuries"].get(pid)
        if periods is None:
            periods=self.client.get("sidelined",player=pid)
        payload={"statistics":accepted,"sidelined":periods,"team_games":team_games,
                 "identity":"exact_api_player_id","complete_prior_year":self.year,"scope":scope}
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO t90_historical_responses(api_player_id,season_year,payload)
                VALUES(:pid,:year,CAST(:payload AS jsonb)) ON CONFLICT(api_player_id,season_year)
                DO UPDATE SET payload=EXCLUDED.payload,fetched_at=now()"""),
                {"pid":pid,"year":self.year,"payload":json.dumps(payload)})
        self.inputs["cached_ids"].add(pid)
        if scope=="full_player_year":self.inputs.setdefault("cached_complete_ids",set()).add(pid)
        return "imported" if accepted else "no_covered_history"
