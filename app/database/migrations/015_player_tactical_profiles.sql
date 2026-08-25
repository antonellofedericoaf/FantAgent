CREATE TABLE IF NOT EXISTS player_tactical_profiles (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    source VARCHAR(30) NOT NULL,
    primary_position VARCHAR(40),
    positions JSON NOT NULL,
    raw_positions JSON,
    profile_url VARCHAR(500),
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_tactical_profile
        UNIQUE (player_id, source)
);

CREATE INDEX IF NOT EXISTS ix_tactical_profile_primary
ON player_tactical_profiles (primary_position);
