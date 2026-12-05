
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
