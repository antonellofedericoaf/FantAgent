-- Foreign competition staging is deliberately independent of Serie A domain tables.
CREATE TABLE t90_competition_responses (
 league_id INTEGER NOT NULL CHECK(league_id IN (39,140)),
 season TEXT NOT NULL CHECK(season ~ '^[0-9]{4}-[0-9]{4}$'),
 request_key TEXT NOT NULL,
 endpoint TEXT NOT NULL,
 parameters JSONB NOT NULL,
 response JSONB NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('complete','empty','partial')),
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season,request_key)
);
CREATE TABLE t90_competition_datasets (
 league_id INTEGER NOT NULL,
 season TEXT NOT NULL,
 kind TEXT NOT NULL,
 external_id TEXT NOT NULL,
 external_team_id INTEGER,
 external_player_id INTEGER,
 external_fixture_id INTEGER,
 temporal_scope TEXT NOT NULL DEFAULT 'season' CHECK(temporal_scope IN ('season','current_snapshot')),
 payload JSONB NOT NULL,
 request_key TEXT NOT NULL,
 imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season,kind,external_id),
 FOREIGN KEY(league_id,season,request_key)
  REFERENCES t90_competition_responses(league_id,season,request_key)
);
CREATE INDEX t90_competition_players ON t90_competition_datasets(league_id,season,external_player_id)
 WHERE external_player_id IS NOT NULL;
CREATE INDEX t90_competition_fixtures ON t90_competition_datasets(league_id,season,external_fixture_id)
 WHERE external_fixture_id IS NOT NULL;
CREATE TABLE t90_competition_import_runs (
 id TEXT PRIMARY KEY,
 league_id INTEGER NOT NULL CHECK(league_id IN (39,140)),
 season TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('running','completed','partial','quota_paused','failed','interrupted')),
 started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 finished_at TIMESTAMPTZ,
 requests_made INTEGER NOT NULL DEFAULT 0,
 cache_hits INTEGER NOT NULL DEFAULT 0,
 summary JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX t90_competition_runs ON t90_competition_import_runs(league_id,season,started_at DESC);
