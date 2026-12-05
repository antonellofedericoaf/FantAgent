CREATE TABLE IF NOT EXISTS site_access_settings (
 id INTEGER PRIMARY KEY CHECK (id=1), revision INTEGER NOT NULL DEFAULT 1,
 pages JSONB NOT NULL DEFAULT '{}'::jsonb,
 guest_profile_limit INTEGER NOT NULL DEFAULT 3 CHECK (guest_profile_limit BETWEEN 0 AND 20),
 trial_enabled BOOLEAN NOT NULL DEFAULT TRUE,
 trial_days INTEGER NOT NULL DEFAULT 7 CHECK (trial_days BETWEEN 1 AND 90),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_by INTEGER REFERENCES saas_users(id) ON DELETE SET NULL
);
INSERT INTO site_access_settings(id) VALUES (1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS premium_trials (
 user_id INTEGER PRIMARY KEY REFERENCES saas_users(id) ON DELETE CASCADE,
 started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 expires_at TIMESTAMPTZ NOT NULL,
 duration_days INTEGER NOT NULL CHECK (duration_days BETWEEN 1 AND 90),
 revoked_at TIMESTAMPTZ,
 revoked_by INTEGER REFERENCES saas_users(id) ON DELETE SET NULL,
 CHECK (expires_at>started_at)
);
CREATE TABLE IF NOT EXISTS guest_profile_sessions (
 visitor_hash TEXT PRIMARY KEY, expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS guest_profile_sessions_expiry_idx ON guest_profile_sessions(expires_at);
CREATE TABLE IF NOT EXISTS guest_profile_views (
 visitor_hash TEXT NOT NULL REFERENCES guest_profile_sessions(visitor_hash) ON DELETE CASCADE,
 player_key TEXT NOT NULL, viewed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(visitor_hash,player_key)
);
