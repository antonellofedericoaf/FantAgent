ALTER TABLE saas_users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMP;
CREATE TABLE IF NOT EXISTS auth_tokens (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL,
    kind VARCHAR(30) NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    used_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_auth_tokens_lookup ON auth_tokens(token_hash, kind);
