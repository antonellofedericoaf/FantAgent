CREATE TABLE IF NOT EXISTS league_simulations (
    id TEXT PRIMARY KEY,
    user_id INTEGER REFERENCES saas_users(id) ON DELETE CASCADE,
    visitor_hash TEXT,
    document JSONB NOT NULL,
    guest_match_index INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP + INTERVAL '1 day',
    CHECK (user_id IS NOT NULL OR visitor_hash IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS league_simulations_owner_idx ON league_simulations(user_id,created_at);
CREATE INDEX IF NOT EXISTS league_simulations_visitor_idx ON league_simulations(visitor_hash,created_at);
CREATE TABLE IF NOT EXISTS league_simulation_shares (
    token TEXT PRIMARY KEY,
    simulation_id TEXT REFERENCES league_simulations(id) ON DELETE SET NULL,
    user_id INTEGER REFERENCES saas_users(id) ON DELETE CASCADE,
    visitor_hash TEXT,
    result JSONB NOT NULL,
    fingerprint TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP + INTERVAL '30 days',
    UNIQUE(simulation_id,fingerprint)
);
CREATE INDEX IF NOT EXISTS league_simulation_shares_expiry_idx ON league_simulation_shares(expires_at);
