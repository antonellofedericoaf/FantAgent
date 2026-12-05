"""Complete, resumable league statistics import; only explicit CLI execution downloads."""
import json
import time
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from sqlalchemy import text
from app.collectors.api_football.client import ApiFootballClient, ApiFootballError, ApiFootballQuotaError
from app.collectors.api_football.collector import ApiFootballCollector
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_dataset_store import ApiFootballDatasetStore
from app.services.api_football_import_service import ApiFootballImportService
from app.services.external_player_history_service import ApiFootballHistoryAdapter


class BulkQuotaStop(RuntimeError):
    def __init__(self,message,reason="quota"):
        super().__init__(message)
        self.reason=reason


class BulkSectionError(RuntimeError):
    pass


class ApiFootballBulkService:
    LOCK_KEY = 90417233

    def __init__(self, client=None, store=None, progress=None, refresh=False, incremental=False):
        self.client = client or ApiFootballClient(max_requests=7500, minimum_interval=.24)
        self.store = store or ApiFootballDatasetStore()
        self.progress = progress or (lambda event: print(json.dumps(event,ensure_ascii=False,default=str),flush=True))
        self.refresh = refresh
        self.incremental = incremental
        self.recent_fixture_ids = set()
        self.errors = []
        self.endpoint_failures = {}
        self.cached_requests = 0
        self.run_id = uuid4().hex
        self.importer = ApiFootballImportService(collector=ApiFootballCollector(self.client))

    def emit(self, **event):
        self.progress({"requests_made":self.client.requests_made,"requests_remaining":self.client.remaining,**event})

    def fetch(self, endpoint, parameters, object_response=False):
        key = self.store.request_key(endpoint,parameters)
        cached = None if self.refresh else self.store.cached(key,None)
        if cached and self.incremental and self.cache_expired(endpoint, parameters, cached):
            cached = None
        if cached:
            self.cached_requests += 1
            if cached["status"] == "error":
                raise BulkSectionError(cached["error_message"])
            return cached["response"], key
        for attempt in range(2):
            try:
                data = (self.client.get_object if object_response else self.client.get)(endpoint,**parameters)
                break
            except ApiFootballError as error:
                if isinstance(error,ApiFootballQuotaError):
                    raise BulkQuotaStop(str(error),error.reason) from None
                if self.client.remaining == 0 or self.client.requests_made >= self.client.max_requests:
                    reason="daily" if self.client.remaining==0 else "run_limit"
                    raise BulkQuotaStop("Quota giornaliera esaurita." if reason=="daily" else "Limite del singolo avvio raggiunto.",reason) from None
                if self.client.rate_remaining == 0 or "HTTP 429" in str(error):
                    if attempt == 0:
                        self.emit(status="rate_limit_wait",seconds=60)
                        time.sleep(30); time.sleep(30)
                        self.client.rate_remaining = None
                        continue
                    raise BulkQuotaStop("Limite al minuto persistente; avanzamento conservato.","minute") from None
                self.store.save_response(key,endpoint,parameters,None,error=str(error))
                raise BulkSectionError(str(error)) from None
        self.store.save_response(key,endpoint,parameters,data)
        return data,key

    def cache_expired(self, endpoint, parameters, cached):
        """Refresh changing data while retaining completed historic match responses."""
        now = datetime.now(timezone.utc)
        fetched = cached["fetched_at"]
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        if cached["status"] == "error":
            return now - fetched >= timedelta(hours=1)
        current_year = now.year - int(now.month < 7)
        historical = parameters.get("season") is not None and int(parameters["season"]) < current_year
        if endpoint == "fixtures" and ("id" in parameters or "ids" in parameters):
            fixtures = cached.get("response") or []
            old_complete = bool(fixtures) and all(
                (r.get("fixture", {}).get("status", {}).get("short") in {"FT", "AET", "PEN"})
                and len(r.get("lineups") or []) >= 2 and len(r.get("players") or []) >= 2
                and datetime.fromisoformat(r["fixture"]["date"].replace("Z", "+00:00")) < now - timedelta(days=7)
                for r in fixtures
            )
            if old_complete:
                return False
            ttl = timedelta(hours=6)
        elif endpoint == "fixtures/statistics":
            if int(parameters.get("fixture", 0)) not in self.recent_fixture_ids:
                return False
            ttl = timedelta(hours=6)
        elif historical:
            return False
        elif endpoint in {"fixtures", "standings", "injuries"}:
            ttl = timedelta(hours=1)
        elif endpoint in {"players", "teams/statistics", "predictions"} or endpoint.startswith("players/top"):
            ttl = timedelta(hours=6)
        elif endpoint in {"players/squads", "transfers", "sidelined"}:
            ttl = timedelta(days=1)
        else:
            ttl = timedelta(days=7)
        return now - fetched >= ttl

    def stage(self, season, name, action):
        try:
            result = action()
            self.emit(season=season,section=name,status="complete",records=result)
            return result
        except BulkSectionError as error:
            self.errors.append({"season":season,"section":name,"message":str(error)})
            self.emit(season=season,section=name,status="unavailable",message=str(error))
            return None

    def run(self, seasons, profiles_only=False):
        self.client.require_configured()
        for season in seasons:
            ApiFootballTeamResolver.season_year(season)
        self.requested_seasons = list(seasons)
        self.mode = "profiles_only" if profiles_only else "all"
        with self.store.engine.connect() as lock:
            locked = lock.execute(text("SELECT pg_try_advisory_lock(:key)"),{"key":self.LOCK_KEY}).scalar()
            lock.commit()
            if not locked:
                raise RuntimeError("Un import statistico completo e gia in esecuzione.")
            self._run_update(seasons,"running")
            completed = []
            status = "completed"
            try:
                for season in seasons:
                    if profiles_only:
                        self.enrich_profiles(season)
                    else:
                        self.season(season)
                    completed.append(season)
                    self._run_update(seasons,"running",completed)
            except BulkQuotaStop as error:
                status = "quota_paused"
                self.stop_reason=error.reason
                self.stop_message=str(error)
                self.emit(status=status,message=str(error),stop_reason=error.reason)
            except BaseException:
                # Full stack/DB connection details must not enter public progress logs.
                status = "failed"
                self._run_update(seasons,status,completed)
                raise
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"),{"key":self.LOCK_KEY}); lock.commit()
            if self.errors and status == "completed":
                status = "partial"
            self._run_update(seasons,status,completed)
            return {"id":self.run_id,"mode":self.mode,"status":status,"completed_seasons":completed,"errors":self.errors,
                    "requests_made":self.client.requests_made,"requests_remaining":self.client.remaining,
                    "cached_requests":self.cached_requests,"stop_reason":getattr(self,"stop_reason",None),
                    "message":getattr(self,"stop_message",None),"inventory":self.store.inventory()}

    def _run_update(self, seasons, status, completed=None):
        with self.store.engine.begin() as connection:
            connection.execute(text("""INSERT INTO api_football_bulk_runs(id,requested_seasons,status,requests_made,requests_remaining,summary)
                VALUES(:id,CAST(:seasons AS JSONB),:status,:requests,:remaining,CAST(:summary AS JSONB))
                ON CONFLICT(id) DO UPDATE SET status=EXCLUDED.status,requests_made=EXCLUDED.requests_made,
                  requests_remaining=EXCLUDED.requests_remaining,summary=EXCLUDED.summary,updated_at=NOW(),
                  finished_at=CASE WHEN EXCLUDED.status='running' THEN NULL ELSE NOW() END"""),
                {"id":self.run_id,"seasons":json.dumps(seasons),"status":status,"requests":self.client.requests_made,
                 "remaining":self.client.remaining,"summary":json.dumps({"completed_seasons":completed or [],"errors":self.errors,"mode":getattr(self,"mode","all"),"stop_reason":getattr(self,"stop_reason",None),"message":getattr(self,"stop_message",None)})})


    def season(self, season):
        year = ApiFootballTeamResolver.season_year(season)
        params = {"league":135,"season":year}
        catalog,key = self.fetch("leagues",{"id":135,"season":year})
        metadata = next((s for row in catalog for s in row.get("seasons",[]) if s.get("year")==year),None)
        if metadata is None:
            raise BulkSectionError("Stagione non disponibile.")
        coverage = metadata.get("coverage") or {}
        self.store.put([self.store.record(season,"league",135,row,key) for row in catalog])
        teams,key = self.fetch("teams",params)
        if not teams:
            raise BulkSectionError("Nessuna squadra nel campionato richiesto.")
        self.store.put([self.store.record(season,"team",row["team"]["id"],row,key,team=row["team"]["id"]) for row in teams])
        fixtures,key = self.fetch("fixtures",params)
        if not fixtures:
            raise BulkSectionError("Calendario vuoto: importazione non completa.")
        self.store.put([self.store.record(season,"fixture",row["fixture"]["id"],row,key,fixture=row["fixture"]["id"]) for row in fixtures])
        finished = [row for row in fixtures if row["fixture"]["status"]["short"] in {"FT","AET","PEN"}]
        self.emit(season=season,section="calendar",status="complete",fixtures=len(fixtures),completed=len(finished))
        self.player_ids = set()
        self.recent_fixture_ids = {int(row["fixture"]["id"]) for row in finished
            if datetime.fromisoformat(row["fixture"]["date"].replace("Z", "+00:00")) >= datetime.now(timezone.utc) - timedelta(days=7)}
        for row in fixtures:
            if row["fixture"]["status"]["short"] not in {"FT","AET","PEN"} and str(row["fixture"]["id"]) not in self.store.matches:
                self.importer.store_fixture(ApiFootballCollector.event(row))
        for index in range(0,len(finished),20):
            ids = [row["fixture"]["id"] for row in finished[index:index+20]]
            self.stage(season,"fixture_details:"+str(index//20+1),lambda ids=ids:self.fixture_details(season,ids))
        self.store.reload_links()
        self.stage(season,"players",lambda:self.players(season,params))
        if coverage.get("standings") is not False:
            self.stage(season,"standings",lambda:self.standings(season,params))
        for row in teams:
            team = row["team"]["id"]
            self.stage(season,"team_statistics:"+str(team),lambda team=team:self.simple(season,"team_season","teams/statistics",{**params,"team":team},team,team=team,object_response=True))
            for kind,endpoint,temporal in [("squad","players/squads","current_snapshot"),("transfers","transfers","career"),("coach","coachs","current_snapshot")]:
                self.stage(season,kind+":"+str(team),lambda kind=kind,endpoint=endpoint,temporal=temporal,team=team:self.simple(season,kind,endpoint,{"team":team},team,team=team,temporal=temporal))
        if year==datetime.now(timezone.utc).year-int(datetime.now(timezone.utc).month<7) and len(teams)==20:
            from app.services.serie_a_eligibility_service import SerieAEligibilityService
            self.stage(season,"serie_a_eligibility_rosters",lambda:SerieAEligibilityService.reconcile(season))
        if coverage.get("injuries") is not False:
            self.stage(season,"injuries",lambda:self.simple(season,"injury","injuries",params,"league"))
        for name in ("topscorers","topassists","topyellowcards","topredcards"):
            self.stage(season,name,lambda name=name:self.simple(season,name,"players/"+name,params,"league"))
        for row in finished:
            fixture = row["fixture"]["id"]
            self.stage(season,"half_statistics:"+str(fixture),lambda fixture=fixture:self.simple(season,"fixture_period_statistics","fixtures/statistics",{"fixture":fixture,"half":"true"},fixture,fixture=fixture))
        current_year = datetime.now(timezone.utc).year - int(datetime.now(timezone.utc).month<7)
        if year==current_year and coverage.get("predictions") is not False:
            for row in fixtures:
                if row["fixture"]["status"]["short"] not in {"NS","TBD"}:
                    continue
                if self.incremental and datetime.fromisoformat(row["fixture"]["date"].replace("Z", "+00:00")) > datetime.now(timezone.utc) + timedelta(days=10):
                    continue
                fixture = row["fixture"]["id"]
                self.stage(season,"prediction:"+str(fixture),lambda fixture=fixture:self.simple(season,"prediction","predictions",{"fixture":fixture},fixture,fixture=fixture,temporal="current_snapshot"))
        self.store.reload_links()
        self.emit(season=season,section="player_career",players=len(self.player_ids),status="running")
        for index,player in enumerate(sorted(self.player_ids),1):
            for kind,endpoint in [("sidelined","sidelined"),("trophies","trophies"),("player_teams","players/teams"),("player_seasons","players/seasons")]:
                if self.endpoint_failures.get(endpoint,0)>=3:
                    continue
                result=self.stage(season,kind+":"+str(player),lambda kind=kind,endpoint=endpoint,player=player:self.simple(season,kind,endpoint,{"player":player},player,player=player,temporal="career"))
                if result is None:
                    self.endpoint_failures[endpoint]=self.endpoint_failures.get(endpoint,0)+1
            if index%25==0:
                self.emit(season=season,section="player_career",completed=index,total=len(self.player_ids),status="running")
                self._run_update(self.requested_seasons,"running")
        self.enrich_profiles(season)
        if year==current_year and len(teams)==20:
            from app.services.serie_a_eligibility_service import SerieAEligibilityService
            self.stage(season,"serie_a_eligibility",lambda:SerieAEligibilityService.reconcile(season))

    def simple(self, season, kind, endpoint, params, scope, *, team=None, player=None, fixture=None, temporal="season", object_response=False):
        response,key = self.fetch(endpoint,params,object_response)
        items = ([response] if response else []) if isinstance(response,dict) else response
        records = []
        if kind == "player_seasons":
            items = [{"player_id":player,"available_seasons":response}]
        for index,row in enumerate(items):
            if not isinstance(row,dict):
                raise ValueError("Formato record statistico non valido.")
            external_player = (row.get("player") or {}).get("id") or player
            external_team = (row.get("team") or {}).get("id") or team
            if external_player and kind in {"injury","topscorers","topassists","topyellowcards","topredcards"}:
                # Transfers include entire club careers: they must not expand the
                # season target set to every player who ever joined these clubs.
                self.player_ids.add(int(external_player))
            if kind=="squad":
                self.player_ids.update(int(p["id"]) for p in row.get("players",[]) if p.get("id"))
            identity = str(scope)+":"+str(index)
            records.append(self.store.record(season,kind,identity,row,key,team=external_team,player=external_player,fixture=fixture,temporal=temporal))
        return self.store.put(records,request_scope=(season,key))

    def standings(self, season, params):
        response,key = self.fetch("standings",params)
        if not any((item.get("league") or {}).get("standings") for item in response):
            raise BulkSectionError("Classifica squadre non disponibile; dati precedenti conservati.")
        records=[]
        for league in response:
            for index,group in enumerate((league.get("league") or {}).get("standings",[])):
                for row in group:
                    team=row["team"]["id"]
                    records.append(self.store.record(season,"standing",str(index)+":"+str(team),row,key,team=team))
        return self.store.put(records,request_scope=(season,key))


    def fixture_details(self, season, fixture_ids, *, validate_fixture=None):
        params = {"id":fixture_ids[0]} if len(fixture_ids)==1 else {"ids":"-".join(map(str,fixture_ids))}
        response,key = self.fetch("fixtures",params)
        returned={row["fixture"]["id"] for row in response}
        if returned != set(fixture_ids):
            raise BulkSectionError("Risposta dettagli partita incompleta: ripetere il controllo.")
        records=[]
        for row in response:
            year=ApiFootballTeamResolver.season_year(season)
            valid = validate_fixture(row) if validate_fixture is not None else (row["league"].get("id")==135 and row["league"].get("season")==year)
            if not valid:
                raise ValueError("Campionato/stagione partita non coerente.")
            competition_id = row["league"]["id"]
            fixture=row["fixture"]["id"]
            self.importer.store_fixture(ApiFootballCollector.event(row))
            try:
                payload=ApiFootballCollector.fixture_payload(row)
                result=self.importer.collect_event(fixture,payload=payload)
                if not result.get("details_complete"):
                    self.errors.append({"season":season,"section":"fixture_details:"+str(fixture),"message":"Presenze o formazioni parziali."})
            except ApiFootballError:
                self.errors.append({"season":season,"section":"fixture_details:"+str(fixture),"message":"Formazioni non disponibili; risposta conservata per verifica."})
            records.append(self.store.record(season,"fixture_detail",fixture,row,key,fixture=fixture,league=competition_id))
            for index,event in enumerate(row.get("events") or []):
                team=(event.get("team") or {}).get("id"); player=(event.get("player") or {}).get("id")
                records.append(self.store.record(season,"fixture_event",str(fixture)+":"+str(index),event,key,team=team,player=player,fixture=fixture,league=competition_id))
            for item in row.get("statistics") or []:
                team=(item.get("team") or {}).get("id")
                records.append(self.store.record(season,"fixture_team_statistics",str(fixture)+":"+str(team),item,key,team=team,fixture=fixture,league=competition_id))
            for item in row.get("players") or []:
                self.player_ids.update(int(p["player"]["id"]) for p in item.get("players",[]) if (p.get("player") or {}).get("id"))
        # Newly created identities are now available to the raw dataset links too.
        self.store.reload_links()
        for record in records:
            record["local_match"]=self.store.matches.get(str(record["fixture"]))
            record["local_player"]=self.store.players.get(str(record["player"]))
        return self.store.put(records,request_scope=(season,key))

    @staticmethod
    def player_rows(season, response):
        year=ApiFootballTeamResolver.season_year(season)
        for item in response:
            profile=item.get("player") or {}
            if not profile.get("id"):
                raise ValueError("Profilo API-Football senza identita.")
            for stats in item.get("statistics") or []:
                league=stats.get("league") or {}; team=stats.get("team") or {}
                if league.get("id")==135 and league.get("season")==year and team.get("id"):
                    yield profile,stats

    def players(self, season, params):
        response,key=self.fetch("players",params)
        if not any(self.player_rows(season,response)):
            raise BulkSectionError("Statistiche stagionali dei calciatori non disponibili; dati precedenti conservati.")
        records=[]; profiles={item["player"]["id"]:item["player"] for item in response if (item.get("player") or {}).get("id")}; external_rows=[]
        self.player_ids.update(int(player) for player in profiles)
        for profile,stats in self.player_rows(season,response):
            player=profile["id"];team=stats["team"]["id"];profiles[player]=profile
            self.player_ids.add(int(player))
            records.append(self.store.record(season,"player_season",str(player)+":"+str(team),{"player":profile,"statistics":stats},key,team=team,player=player))
            local=self.store.players.get(str(player))
            if local is not None:
                games=stats.get("games") or {};goals=stats.get("goals") or {};number=ApiFootballHistoryAdapter._number
                external_rows.append({"player_id":local,"external":str(player),"season":season,"team":stats["team"]["name"],
                    "appearances":number(games.get("appearences"),True),"starts":number(games.get("lineups"),True),
                    "minutes":number(games.get("minutes"),True),"goals":number(goals.get("total"),True),
                    "assists":number(goals.get("assists"),True),"rating":number(games.get("rating")),"raw":json.dumps(stats)})
        for player,profile in profiles.items():
            records.append(self.store.record(season,"player_profile",player,profile,key,player=player,temporal="current_snapshot"))
        count=self.store.put(records,request_scope=(season,key))
        if external_rows:
            with self.store.engine.begin() as connection:
                connection.execute(text("""INSERT INTO player_external_season_stats(player_id,source,external_player_id,
                    season,team_name,team_country,competition_name,competition_id,appearances,starts,minutes,
                    goals,assists,average_rating,raw_stats,verification_status)
                    VALUES(:player_id,'api_football',:external,:season,:team,'Italy','Serie A',135,:appearances,:starts,
                    :minutes,:goals,:assists,:rating,CAST(:raw AS JSONB),'verified')
                    ON CONFLICT(player_id,source,season,competition_id,team_name) DO UPDATE SET
                      appearances=EXCLUDED.appearances,starts=EXCLUDED.starts,minutes=EXCLUDED.minutes,
                      goals=EXCLUDED.goals,assists=EXCLUDED.assists,average_rating=EXCLUDED.average_rating,
                      raw_stats=EXCLUDED.raw_stats,verification_status='verified',updated_at=NOW()"""), external_rows)
        return count


    def enrich_profiles(self, season):
        """Get profiles missing from league statistics (for example unused substitutes)."""
        self.player_ids=set()
        with self.store.engine.connect() as connection:
            ids={int(row[0]) for row in connection.execute(text("""SELECT DISTINCT x.external_id
                FROM player_external_identities x JOIN appearances a ON a.player_id=x.player_id AND a.source=x.source
                JOIN matches m ON m.id=a.match_id WHERE x.source='api_football' AND m.football_season=:season"""),{"season":season})}
            existing={int(row[0]) for row in connection.execute(text("SELECT external_id FROM api_football_datasets WHERE season=:season AND kind='player_profile'"),{"season":season})}
            for row in connection.execute(text("SELECT payload FROM api_football_datasets WHERE season=:season AND kind='squad'"),{"season":season}):
                ids.update(int(player["id"]) for player in row[0].get("players",[]) if player.get("id"))
        for player in sorted(ids-existing):
            def fetch_profile(player=player):
                response,key=self.fetch("players/profiles",{"player":player})
                if len(response)!=1 or (response[0].get("player") or {}).get("id")!=player:
                    raise BulkSectionError("Profilo non disponibile o identita non coerente.")
                record=self.store.record(season,"player_profile",player,response[0]["player"],key,player=player,temporal="current_snapshot")
                return self.store.put([record],request_scope=(season,key))
            self.stage(season,"profile:"+str(player),fetch_profile)
