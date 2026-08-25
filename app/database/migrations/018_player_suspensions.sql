CREATE TABLE IF NOT EXISTS player_suspensions (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    source VARCHAR(30) NOT NULL DEFAULT 'lega_serie_a',
    source_url VARCHAR(500) NOT NULL,
    season VARCHAR(20),
    source_matchday INTEGER,
    matches_total INTEGER NOT NULL,
    decision_date VARCHAR(10) NOT NULL,
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_suspension_source
        UNIQUE (player_id, source_url)
);

CREATE INDEX IF NOT EXISTS ix_player_suspensions_season
ON player_suspensions (season, source_matchday);
