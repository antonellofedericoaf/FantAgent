CREATE TABLE IF NOT EXISTS fantacalcio_import_runs (
 id SERIAL PRIMARY KEY,
 data_type VARCHAR(30) NOT NULL,
 season VARCHAR(20) NOT NULL,
 source_url VARCHAR(1000) NOT NULL,
 captured_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 row_count INTEGER NOT NULL DEFAULT 0,
 matched_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS fantacalcio_quotation_snapshots (
 id SERIAL PRIMARY KEY,
 run_id INTEGER NOT NULL REFERENCES fantacalcio_import_runs(id) ON DELETE CASCADE,
 player_id INTEGER REFERENCES players(id),
 external_player_id INTEGER NOT NULL,
 player_name VARCHAR(150) NOT NULL,
 team_code VARCHAR(20),
 team_slug VARCHAR(100),
 classic_role VARCHAR(20),
 mantra_roles JSONB NOT NULL DEFAULT '[]'::jsonb,
 classic_initial INTEGER,
 classic_current INTEGER,
 classic_fvm INTEGER,
 mantra_initial INTEGER,
 mantra_current INTEGER,
 mantra_fvm INTEGER,
 captured_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT uq_fantacalcio_quote_run_player UNIQUE (run_id, external_player_id)
);

CREATE TABLE IF NOT EXISTS fantacalcio_stat_snapshots (
 id SERIAL PRIMARY KEY,
 run_id INTEGER NOT NULL REFERENCES fantacalcio_import_runs(id) ON DELETE CASCADE,
 player_id INTEGER REFERENCES players(id),
 external_player_id INTEGER NOT NULL,
 player_name VARCHAR(150) NOT NULL,
 team_code VARCHAR(20),
 team_slug VARCHAR(100),
 classic_role VARCHAR(20),
 mantra_roles JSONB NOT NULL DEFAULT '[]'::jsonb,
 appearances INTEGER,
 average_rating FLOAT,
 fantasy_average FLOAT,
 goals INTEGER,
 goals_conceded INTEGER,
 penalties_scored INTEGER,
 penalties_taken INTEGER,
 penalties_saved INTEGER,
 assists INTEGER,
 yellow_cards INTEGER,
 red_cards INTEGER,
 captured_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT uq_fantacalcio_stats_run_player UNIQUE (run_id, external_player_id)
);

CREATE INDEX IF NOT EXISTS ix_fc_import_runs_type_date
 ON fantacalcio_import_runs (data_type, captured_at DESC);
CREATE INDEX IF NOT EXISTS ix_fc_quotes_player_date
 ON fantacalcio_quotation_snapshots (external_player_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS ix_fc_quotes_internal_player
 ON fantacalcio_quotation_snapshots (player_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS ix_fc_stats_player_date
 ON fantacalcio_stat_snapshots (external_player_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS ix_fc_stats_internal_player
 ON fantacalcio_stat_snapshots (player_id, captured_at DESC);
