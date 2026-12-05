-- Associations are private to the account/browser and only used by the league simulator.
CREATE TABLE IF NOT EXISTS league_simulator_player_associations (
    owner_key TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_role TEXT NOT NULL CHECK (source_role IN ('P','D','C','A')),
    club_code TEXT NOT NULL DEFAULT '',
    player_id INTEGER NOT NULL REFERENCES players(id),
    confirmed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ,
    PRIMARY KEY (owner_key, source_name, source_role, club_code)
);
CREATE INDEX IF NOT EXISTS idx_simulator_associations_expiry
    ON league_simulator_player_associations(expires_at) WHERE expires_at IS NOT NULL;
