CREATE TABLE IF NOT EXISTS match_external_identities (
    id SERIAL PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES matches(id),
    source VARCHAR(30) NOT NULL,
    external_id VARCHAR(100) NOT NULL,
    source_url VARCHAR(500),
    matched_by VARCHAR(30) NOT NULL,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_match_external_identity
        UNIQUE (source, external_id)
);

CREATE TABLE IF NOT EXISTS match_team_lineups (
    id SERIAL PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES matches(id),
    team_name VARCHAR(100) NOT NULL,
    source VARCHAR(30) NOT NULL,
    formation VARCHAR(20),
    confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    raw_data JSONB,
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_match_team_lineup
        UNIQUE (match_id, team_name, source)
);

CREATE TABLE IF NOT EXISTS appearance_advanced_stats (
    id SERIAL PRIMARY KEY,
    appearance_id INTEGER NOT NULL REFERENCES appearances(id),
    source VARCHAR(30) NOT NULL,
    passes_attempted INTEGER,
    passes_completed INTEGER,
    key_passes INTEGER,
    shots INTEGER,
    shots_on_target INTEGER,
    tackles INTEGER,
    interceptions INTEGER,
    duels_won INTEGER,
    rating FLOAT,
    raw_stats JSONB NOT NULL,
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_appearance_advanced_stat
        UNIQUE (appearance_id, source)
);

CREATE INDEX IF NOT EXISTS ix_match_team_lineups_team
ON match_team_lineups (team_name, collected_at);
