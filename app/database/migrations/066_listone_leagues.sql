-- Shared-list leagues retain per-team uniqueness and all exclusive-league guarantees.
ALTER TABLE league_teams ADD COLUMN roster_status text NOT NULL DEFAULT 'READY'
 CHECK(roster_status IN ('DRAFT','READY'));
ALTER TABLE league_teams ADD COLUMN roster_revision integer NOT NULL DEFAULT 0;
ALTER TABLE league_rosters ADD COLUMN exclusive_season_id text REFERENCES league_seasons(id);
CREATE UNIQUE INDEX league_exclusive_player ON league_rosters(exclusive_season_id,player_id)
 WHERE released_at IS NULL AND exclusive_season_id IS NOT NULL;
CREATE UNIQUE INDEX league_team_unique_player ON league_rosters(team_id,player_id) WHERE released_at IS NULL;
DROP INDEX league_unique_owned_player;
CREATE FUNCTION set_league_roster_exclusivity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF EXISTS(SELECT 1 FROM league_seasons WHERE id=NEW.season_id AND settings->>'roster_mode'='listone')
 THEN NEW.exclusive_season_id=NULL; ELSE NEW.exclusive_season_id=NEW.season_id; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_roster_exclusivity BEFORE INSERT OR UPDATE ON league_rosters
 FOR EACH ROW EXECUTE FUNCTION set_league_roster_exclusivity();
CREATE FUNCTION protect_league_roster_mode() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF COALESCE(OLD.settings->>'roster_mode','exclusive') IS DISTINCT FROM COALESCE(NEW.settings->>'roster_mode','exclusive')
 AND (EXISTS(SELECT 1 FROM league_teams WHERE season_id=OLD.id)
 OR EXISTS(SELECT 1 FROM league_competitions WHERE season_id=OLD.id))
 THEN RAISE EXCEPTION 'Tipo di rosa non modificabile dopo la creazione delle squadre' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_roster_mode_guard BEFORE UPDATE ON league_seasons
 FOR EACH ROW EXECUTE FUNCTION protect_league_roster_mode();

CREATE OR REPLACE FUNCTION check_active_league_teams() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid text; state text; mode text; shared boolean; cap integer; cnt integer; invalid boolean;
BEGIN
 IF TG_TABLE_NAME='league_seasons' THEN sid=NEW.id; ELSE sid=NEW.season_id; END IF;
 SELECT status,settings->>'game_mode',COALESCE(settings->>'roster_mode','exclusive')='listone',max_teams
 INTO state,mode,shared,cap FROM league_seasons WHERE id=sid;
 SELECT count(*) INTO cnt FROM league_teams WHERE season_id=sid;
 IF cnt>cap OR (state='ACTIVE' AND cnt<CASE WHEN shared THEN 1 ELSE 2 END)
 THEN RAISE EXCEPTION 'Numero squadre non valido' USING ERRCODE='23514'; END IF;
 IF state='ACTIVE' OR shared THEN
  SELECT EXISTS(
   SELECT t.id FROM league_teams t LEFT JOIN league_rosters r ON r.team_id=t.id AND r.released_at IS NULL
   WHERE t.season_id=sid GROUP BY t.id,t.roster_status
   HAVING (shared AND t.roster_status='DRAFT' AND count(r.id)<>0)
    OR ((NOT shared OR t.roster_status='READY') AND
     (count(r.id)<>25 OR count(r.id) FILTER(WHERE r.role='P')<>3
      OR (mode='classic' AND (count(r.id) FILTER(WHERE r.role='D')<>8
       OR count(r.id) FILTER(WHERE r.role='C')<>8 OR count(r.id) FILTER(WHERE r.role='A')<>6))))
  ) INTO invalid;
  IF invalid THEN RAISE EXCEPTION 'Rosa incompleta: confermare tutti i 25 calciatori insieme' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION check_managed_roster() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE tid text; cnt integer; p integer; d integer; c integer; a integer; mode text; state text; shared boolean; ready text;
BEGIN
 FOR tid IN SELECT DISTINCT x FROM unnest(ARRAY[
 CASE WHEN TG_OP<>'DELETE' THEN NEW.team_id ELSE NULL END,
 CASE WHEN TG_OP<>'INSERT' THEN OLD.team_id ELSE NULL END]) x WHERE x IS NOT NULL LOOP
 SELECT s.status,s.settings->>'game_mode',COALESCE(s.settings->>'roster_mode','exclusive')='listone',t.roster_status
 INTO state,mode,shared,ready FROM league_teams t JOIN league_seasons s ON s.id=t.season_id WHERE t.id=tid;
 IF state='ACTIVE' OR shared THEN
 SELECT count(*),count(*) FILTER(WHERE role='P'),count(*) FILTER(WHERE role='D'),
 count(*) FILTER(WHERE role='C'),count(*) FILTER(WHERE role='A') INTO cnt,p,d,c,a
 FROM league_rosters WHERE team_id=tid AND released_at IS NULL;
 IF (shared AND ready='DRAFT' AND cnt<>0) OR
 ((NOT shared OR ready='READY') AND (cnt<>25 OR p<>3 OR (mode='classic' AND (d<>8 OR c<>8 OR a<>6))))
 THEN RAISE EXCEPTION 'Ogni rosa confermata richiede 25 calciatori con i ruoli previsti' USING ERRCODE='23514'; END IF;
 END IF; END LOOP; RETURN NULL;
END $$;
CREATE TABLE league_listone_changes (
 team_id text NOT NULL REFERENCES league_teams(id), real_round integer NOT NULL CHECK(real_round BETWEEN 1 AND 39),
 used integer NOT NULL DEFAULT 0 CHECK(used>=0), PRIMARY KEY(team_id,real_round));
CREATE TABLE league_listone_requests (
 team_id text NOT NULL REFERENCES league_teams(id), request_key text NOT NULL,
 payload_hash text NOT NULL, response jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(team_id,request_key));
-- First observation of a final score is a conservative end timestamp, never kickoff + guessed duration.
CREATE TABLE league_listone_fixture_windows (
 season text NOT NULL, external_id text NOT NULL, real_round integer NOT NULL,
 lock_at timestamptz NOT NULL, finished_at timestamptz, excluded boolean NOT NULL DEFAULT false,
 PRIMARY KEY(season,external_id));

-- Backfill only after DDL: existing deferred roster triggers must not precede index creation.
UPDATE league_rosters SET exclusive_season_id=season_id;
