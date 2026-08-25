CREATE TABLE IF NOT EXISTS player_external_season_stats (
    id BIGSERIAL PRIMARY KEY,
    player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    source VARCHAR(40) NOT NULL,
    external_player_id VARCHAR(80) NOT NULL,
    season VARCHAR(20) NOT NULL,
    team_name VARCHAR(160) NOT NULL,
    team_country VARCHAR(80),
    competition_name VARCHAR(160) NOT NULL,
    competition_id BIGINT,
    appearances INTEGER NOT NULL DEFAULT 0,
    starts INTEGER NOT NULL DEFAULT 0,
    minutes INTEGER NOT NULL DEFAULT 0,
    goals INTEGER NOT NULL DEFAULT 0,
    assists INTEGER NOT NULL DEFAULT 0,
    average_rating NUMERIC(5,2),
    verification_status VARCHAR(30) NOT NULL DEFAULT 'verified',
    identity_confidence NUMERIC(5,4) NOT NULL DEFAULT 1,
    raw_stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_player_external_season_competition
        UNIQUE (player_id, source, season, competition_id, team_name)
);

CREATE INDEX IF NOT EXISTS ix_player_external_season_lookup
    ON player_external_season_stats (player_id, season);

COMMENT ON TABLE player_external_season_stats IS
    'Archivio separato Altri: statistiche storiche esterne usate solo dai modelli, senza creare appartenenze a squadre Serie A.';
