CREATE TABLE IF NOT EXISTS fantasy_saved_squads (
    id BIGSERIAL PRIMARY KEY,
    league_name VARCHAR(160) NOT NULL,
    team_name VARCHAR(160) NOT NULL,
    season VARCHAR(20) NOT NULL,
    initial_budget INTEGER NOT NULL CHECK (initial_budget > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_fantasy_saved_squad UNIQUE (league_name, team_name, season)
);

CREATE TABLE IF NOT EXISTS fantasy_saved_squad_members (
    id BIGSERIAL PRIMARY KEY,
    squad_id BIGINT NOT NULL REFERENCES fantasy_saved_squads(id) ON DELETE CASCADE,
    external_player_id BIGINT NOT NULL,
    player_name VARCHAR(180) NOT NULL,
    classic_role VARCHAR(2) NOT NULL,
    acquisition_price INTEGER NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    removed_at TIMESTAMPTZ,
    CONSTRAINT uq_fantasy_active_member UNIQUE NULLS NOT DISTINCT
        (squad_id, external_player_id, removed_at)
);

CREATE INDEX IF NOT EXISTS ix_fantasy_saved_members_active
ON fantasy_saved_squad_members (squad_id) WHERE removed_at IS NULL;

CREATE TABLE IF NOT EXISTS fantasy_saved_squad_moves (
    id BIGSERIAL PRIMARY KEY,
    squad_id BIGINT NOT NULL REFERENCES fantasy_saved_squads(id) ON DELETE CASCADE,
    outgoing_external_player_id BIGINT,
    outgoing_player_name VARCHAR(180),
    outgoing_price INTEGER,
    incoming_external_player_id BIGINT,
    incoming_player_name VARCHAR(180),
    incoming_price INTEGER,
    role VARCHAR(2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_fantasy_saved_moves_squad
ON fantasy_saved_squad_moves (squad_id, created_at DESC);
