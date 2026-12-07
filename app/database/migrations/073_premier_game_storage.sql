-- Premier fantasy game: shared users, isolated players/rosters/fixtures/league state.
CREATE SCHEMA t90_premier_game;
SET LOCAL search_path TO t90_premier_game,public;
CREATE TABLE teams (LIKE public.teams INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES);
CREATE TABLE players (LIKE public.players INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES);
CREATE TABLE matches (LIKE public.matches INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES);

-- Shared league schema snapshot: 061_managed_leagues_and_publications.sql

CREATE TABLE leagues (
 id text PRIMARY KEY, name text NOT NULL CHECK(length(name) BETWEEN 1 AND 100),
 admin_user_id integer NOT NULL REFERENCES saas_users(id), invite_code text NOT NULL UNIQUE,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE league_members (
 league_id text REFERENCES leagues(id) ON DELETE CASCADE, user_id integer REFERENCES saas_users(id),
 role text NOT NULL DEFAULT 'manager' CHECK(role IN ('commissioner','manager','spectator')),
 PRIMARY KEY(league_id,user_id));
CREATE TABLE league_seasons (
 id text PRIMARY KEY, league_id text NOT NULL REFERENCES leagues(id),
 season text NOT NULL CHECK(season ~ '^20[0-9]{2}-20[0-9]{2}$'),
 max_teams integer NOT NULL CHECK(max_teams BETWEEN 2 AND 64),
 initial_budget integer NOT NULL CHECK(initial_budget BETWEEN 1 AND 1000000000),
 settings jsonb NOT NULL, status text NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','ACTIVE','ARCHIVED')),
 revision integer NOT NULL DEFAULT 1, UNIQUE(league_id,season), UNIQUE(id,league_id));
CREATE TABLE league_teams (
 id text PRIMARY KEY, league_id text NOT NULL, season_id text NOT NULL, user_id integer REFERENCES saas_users(id),
 team_name text NOT NULL, name_key text NOT NULL, credits integer NOT NULL CHECK(credits>=0), logo_url text,
 FOREIGN KEY(season_id,league_id) REFERENCES league_seasons(id,league_id),
 UNIQUE(season_id,name_key), UNIQUE(season_id,user_id), UNIQUE(id,season_id));
CREATE TABLE league_team_claims (
 id text PRIMARY KEY, team_id text NOT NULL REFERENCES league_teams(id),
 user_id integer NOT NULL REFERENCES saas_users(id), status text NOT NULL DEFAULT 'PENDING'
 CHECK(status IN ('PENDING','ACCEPTED','REJECTED')), created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz);
CREATE UNIQUE INDEX league_pending_claim ON league_team_claims(team_id,user_id) WHERE status='PENDING';
CREATE TABLE league_rosters (
 id bigserial PRIMARY KEY, league_id text NOT NULL, season_id text NOT NULL, team_id text NOT NULL,
 player_id integer NOT NULL REFERENCES players(id), role text NOT NULL CHECK(role IN ('P','D','C','A')),
 mantra_roles text, purchase_price integer NOT NULL CHECK(purchase_price>=0),
 acquired_at timestamptz NOT NULL DEFAULT now(), released_at timestamptz,
 FOREIGN KEY(team_id,season_id) REFERENCES league_teams(id,season_id),
 FOREIGN KEY(season_id,league_id) REFERENCES league_seasons(id,league_id));
CREATE UNIQUE INDEX league_unique_owned_player ON league_rosters(season_id,player_id) WHERE released_at IS NULL;
CREATE INDEX league_roster_team ON league_rosters(team_id) WHERE released_at IS NULL;
CREATE TABLE league_competitions (
 id text PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id),
 name text NOT NULL, type text NOT NULL CHECK(type IN ('SCONTRI_DIRETTI','PUNTI_TOTALI')));
CREATE TABLE league_rounds (
 id text PRIMARY KEY, competition_id text NOT NULL REFERENCES league_competitions(id),
 real_round integer NOT NULL CHECK(real_round BETWEEN 1 AND 38), ordinal integer NOT NULL,
 deadline timestamptz NOT NULL, rules jsonb NOT NULL, locked_at timestamptz, roster_snapshot jsonb,
 calculation_revision integer NOT NULL DEFAULT 0, calculated_at timestamptz, calculation_fingerprint text,
 UNIQUE(competition_id,real_round));
CREATE TABLE league_matches (
 id text PRIMARY KEY, round_id text NOT NULL REFERENCES league_rounds(id),
 home_team_id text NOT NULL REFERENCES league_teams(id), away_team_id text REFERENCES league_teams(id),
 home_points numeric(9,2), away_points numeric(9,2), home_goals integer, away_goals integer,
 is_calculated boolean NOT NULL DEFAULT false, CHECK(home_team_id<>away_team_id), UNIQUE(round_id,home_team_id));
CREATE TABLE league_lineups (
 id text PRIMARY KEY, round_id text NOT NULL REFERENCES league_rounds(id), team_id text NOT NULL REFERENCES league_teams(id),
 formation text NOT NULL, starters jsonb NOT NULL, bench jsonb NOT NULL, captain_id integer, vice_captain_id integer,
 submitted_at timestamptz NOT NULL DEFAULT now(), revision integer NOT NULL DEFAULT 1,
 submitted_by integer REFERENCES saas_users(id), UNIQUE(round_id,team_id));
CREATE TABLE league_lineup_history (
 id bigserial PRIMARY KEY, round_id text NOT NULL REFERENCES league_rounds(id),
 team_id text NOT NULL REFERENCES league_teams(id), payload jsonb NOT NULL, actor_id integer REFERENCES saas_users(id),
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE league_results (
 round_id text REFERENCES league_rounds(id), team_id text REFERENCES league_teams(id), points numeric(9,2) NOT NULL,
 goals integer NOT NULL, detail jsonb NOT NULL, publication_versions jsonb NOT NULL, PRIMARY KEY(round_id,team_id));
CREATE TABLE league_result_history (
 id bigserial PRIMARY KEY, round_id text NOT NULL REFERENCES league_rounds(id), revision integer NOT NULL,
 payload jsonb NOT NULL, fingerprint text NOT NULL, actor_id integer REFERENCES saas_users(id),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(round_id,revision));
CREATE TABLE league_roster_imports (
 id text PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id), actor_id integer NOT NULL REFERENCES saas_users(id),
 source_hash text NOT NULL, document jsonb NOT NULL, committed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL DEFAULT now()+interval '1 day');
CREATE TABLE league_trades (
 id text PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id),
 proposer_team_id text NOT NULL REFERENCES league_teams(id), receiver_team_id text NOT NULL REFERENCES league_teams(id),
 offered_player_ids jsonb NOT NULL, requested_player_ids jsonb NOT NULL,
 offered_credits integer NOT NULL DEFAULT 0 CHECK(offered_credits>=0),
 requested_credits integer NOT NULL DEFAULT 0 CHECK(requested_credits>=0),
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','PENDING_ADMIN','ACCEPTED','REJECTED','CANCELLED','EXPIRED')),
 created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz,
 expires_at timestamptz NOT NULL DEFAULT now()+interval '3 days', CHECK(proposer_team_id<>receiver_team_id));
CREATE TABLE league_market_logs (
 id bigserial PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id), actor_id integer REFERENCES saas_users(id),
 action_type text NOT NULL, description text NOT NULL, details jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE league_credit_ledger (
 id bigserial PRIMARY KEY, team_id text NOT NULL REFERENCES league_teams(id), movement_id bigint REFERENCES league_market_logs(id),
 amount integer NOT NULL, balance_after integer NOT NULL CHECK(balance_after>=0), created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE vt90_publications (
 id text PRIMARY KEY, match_id integer NOT NULL REFERENCES matches(id), season text NOT NULL,
 round_number integer NOT NULL CHECK(round_number BETWEEN 1 AND 38), revision integer NOT NULL,
 source_fingerprint text NOT NULL, model text NOT NULL, payload jsonb NOT NULL,
 published_by integer NOT NULL REFERENCES saas_users(id), published_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(match_id,revision));
CREATE INDEX vt90_publication_round ON vt90_publications(season,round_number,match_id,revision DESC);
CREATE FUNCTION check_managed_roster() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE tid text; cnt integer; p integer; d integer; c integer; a integer; mode text; state text;
BEGIN
 FOR tid IN SELECT DISTINCT x FROM unnest(ARRAY[
 CASE WHEN TG_OP<>'DELETE' THEN NEW.team_id ELSE NULL END,
 CASE WHEN TG_OP<>'INSERT' THEN OLD.team_id ELSE NULL END]) x WHERE x IS NOT NULL LOOP
 SELECT s.status,s.settings->>'game_mode' INTO state,mode
 FROM league_teams t JOIN league_seasons s ON s.id=t.season_id WHERE t.id=tid;
 IF state='ACTIVE' THEN
 SELECT count(*),count(*) FILTER(WHERE role='P'),count(*) FILTER(WHERE role='D'),
 count(*) FILTER(WHERE role='C'),count(*) FILTER(WHERE role='A') INTO cnt,p,d,c,a
 FROM league_rosters WHERE team_id=tid AND released_at IS NULL;
 IF cnt<>25 OR p<>3 OR (mode='classic' AND (d<>8 OR c<>8 OR a<>6)) THEN
 RAISE EXCEPTION 'Ogni rosa deve contenere 25 calciatori con i ruoli previsti' USING ERRCODE='23514';
 END IF; END IF; END LOOP; RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER league_roster_invariant AFTER INSERT OR UPDATE OR DELETE ON league_rosters
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_managed_roster();


-- Shared league schema snapshot: 062_managed_league_integrity.sql

-- Enforce season boundaries even for operations outside the HTTP service.
CREATE FUNCTION check_league_round_team_scope() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE expected text; actual text;
BEGIN
 SELECT cp.season_id INTO expected FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id WHERE r.id=NEW.round_id;
 IF TG_TABLE_NAME='league_matches' THEN
  SELECT season_id INTO actual FROM league_teams WHERE id=NEW.home_team_id;
  IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Squadra fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
  IF NEW.away_team_id IS NOT NULL THEN
   SELECT season_id INTO actual FROM league_teams WHERE id=NEW.away_team_id;
   IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Avversario fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
  END IF;
 ELSE
  SELECT season_id INTO actual FROM league_teams WHERE id=NEW.team_id;
  IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Squadra fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_match_scope BEFORE INSERT OR UPDATE ON league_matches
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE TRIGGER league_lineup_scope BEFORE INSERT OR UPDATE ON league_lineups
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE TRIGGER league_result_scope BEFORE INSERT OR UPDATE ON league_results
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE FUNCTION check_active_league_teams() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid text; state text; mode text; cap integer; cnt integer; invalid boolean;
BEGIN
 IF TG_TABLE_NAME='league_seasons' THEN sid=NEW.id; ELSE sid=NEW.season_id; END IF;
 SELECT status,settings->>'game_mode',max_teams INTO state,mode,cap FROM league_seasons WHERE id=sid;
 IF state='ACTIVE' THEN
  SELECT count(*) INTO cnt FROM league_teams WHERE season_id=sid;
  IF cnt<2 OR cnt>cap THEN RAISE EXCEPTION 'Numero squadre non valido per la stagione attiva' USING ERRCODE='23514'; END IF;
  SELECT EXISTS(
   SELECT t.id FROM league_teams t LEFT JOIN league_rosters r ON r.team_id=t.id AND r.released_at IS NULL
   WHERE t.season_id=sid GROUP BY t.id
   HAVING count(r.id)<>25 OR count(r.id) FILTER(WHERE r.role='P')<>3
    OR (mode='classic' AND (count(r.id) FILTER(WHERE r.role='D')<>8
     OR count(r.id) FILTER(WHERE r.role='C')<>8 OR count(r.id) FILTER(WHERE r.role='A')<>6))
  ) INTO invalid;
  IF invalid THEN RAISE EXCEPTION 'Rose incomplete: servono 25 calciatori per squadra' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER league_active_integrity AFTER INSERT OR UPDATE ON league_seasons
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_active_league_teams();
CREATE CONSTRAINT TRIGGER league_team_integrity AFTER INSERT OR UPDATE ON league_teams
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_active_league_teams();
CREATE FUNCTION check_league_trade_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM league_teams WHERE id=NEW.proposer_team_id AND season_id=NEW.season_id)
 OR NOT EXISTS(SELECT 1 FROM league_teams WHERE id=NEW.receiver_team_id AND season_id=NEW.season_id)
 THEN RAISE EXCEPTION 'Scambio tra stagioni diverse non consentito' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_trade_scope BEFORE INSERT OR UPDATE ON league_trades FOR EACH ROW EXECUTE FUNCTION check_league_trade_scope();
CREATE INDEX league_publications_publisher ON vt90_publications(published_by);
CREATE INDEX league_lineup_round ON league_lineups(round_id);
CREATE INDEX league_trade_season ON league_trades(season_id,status);


-- Shared league schema snapshot: 063_publication_revision_reverts.sql
-- Restoring an older source state creates a new, traceable publication revision.
ALTER TABLE vt90_publications DROP CONSTRAINT IF EXISTS vt90_publications_match_id_source_fingerprint_key;


-- Shared league schema snapshot: 065_league_team_invitations.sql

ALTER TABLE league_teams ADD COLUMN assignment_revision integer NOT NULL DEFAULT 0;
CREATE TABLE league_team_invitations (
 id text PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id),
 team_id text NOT NULL, recipient_email text NOT NULL CHECK(length(recipient_email)<=320),
 email_key text NOT NULL, expected_user_id integer REFERENCES saas_users(id),
 assignment_revision integer NOT NULL, created_by integer NOT NULL REFERENCES saas_users(id),
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN('PENDING','ACCEPTED','DECLINED','REVOKED')),
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL DEFAULT now()+interval '7 days',
 resolved_at timestamptz, resolved_by integer REFERENCES saas_users(id),
 delivery_status text NOT NULL DEFAULT 'not_sent' CHECK(delivery_status IN('not_sent','smtp','not_configured','failed')),
 FOREIGN KEY(team_id,season_id) REFERENCES league_teams(id,season_id));
CREATE UNIQUE INDEX league_team_pending_invite ON league_team_invitations(team_id) WHERE status='PENDING';
CREATE INDEX league_team_invite_inbox ON league_team_invitations(email_key,status,expires_at);


-- Shared league schema snapshot: 066_listone_leagues.sql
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


CREATE VIEW api_football_datasets AS
 SELECT row_number() OVER(ORDER BY kind,external_id) AS id,league_id,season,kind,external_id,
 external_team_id,external_player_id,external_fixture_id,external_team_id AS local_team_id,
 external_player_id AS local_player_id,external_fixture_id AS local_match_id,
 temporal_scope,payload,request_key,imported_at
 FROM public.t90_competition_datasets WHERE league_id=39;
CREATE VIEW fantacalcio_import_runs AS
 SELECT row_number() OVER(ORDER BY season)::integer AS id,season,'quotations'::text AS data_type,
 'T90 Leagues preview'::text AS source_url,max(calculated_at)::timestamp AS captured_at,
 count(*)::integer AS row_count,count(*)::integer AS matched_count
 FROM public.t90_competition_quotations WHERE league_id=39 GROUP BY season;
CREATE VIEW fantacalcio_quotation_snapshots AS
 SELECT (q.player_id::bigint*100000+q.revision)::bigint AS id,ir.id AS run_id,q.player_id,
 q.player_id AS external_player_id,q.features->>'name' AS player_name,
 q.features->>'team_id' AS team_code,''::text AS team_slug,q.features->>'role' AS classic_role,
 '[]'::jsonb AS mantra_roles,q.generated_price AS classic_initial,
 COALESCE(q.manual_price,q.generated_price) AS classic_current,NULL::integer AS classic_fvm,
 NULL::integer AS mantra_initial,NULL::integer AS mantra_current,NULL::integer AS mantra_fvm,
 q.updated_at::timestamp AS captured_at
 FROM public.t90_competition_quotations q JOIN fantacalcio_import_runs ir USING(season) WHERE q.league_id=39;
RESET search_path;
