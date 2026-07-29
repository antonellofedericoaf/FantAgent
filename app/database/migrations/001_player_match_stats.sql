ALTER TABLE matches
    ADD COLUMN IF NOT EXISTS external_source VARCHAR(30),
    ADD COLUMN IF NOT EXISTS external_id VARCHAR(50),
    ADD COLUMN IF NOT EXISTS source_season VARCHAR(20),
    ADD COLUMN IF NOT EXISTS football_season VARCHAR(20),
    ADD COLUMN IF NOT EXISTS competition_type VARCHAR(30),
    ADD COLUMN IF NOT EXISTS match_url VARCHAR(500);

CREATE UNIQUE INDEX IF NOT EXISTS
    uq_matches_source_external_id
ON matches (external_source, external_id);

ALTER TABLE appearances
    ADD COLUMN IF NOT EXISTS source VARCHAR(30) DEFAULT 'diretta',
    ADD COLUMN IF NOT EXISTS rating DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS on_bench BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS absence_status VARCHAR(100);

UPDATE appearances
SET source = 'diretta'
WHERE source IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS
    uq_appearances_match_player_source
ON appearances (match_id, player_id, source);

CREATE TABLE IF NOT EXISTS player_stats (
    id SERIAL PRIMARY KEY,
    appearance_id INTEGER NOT NULL
        REFERENCES appearances(id),
    goals INTEGER,
    assists INTEGER,
    yellow_cards INTEGER,
    red_cards INTEGER,
    saves INTEGER,
    shots_faced INTEGER,
    raw_stats JSON,
    CONSTRAINT uq_player_stats_appearance
        UNIQUE (appearance_id)
);
