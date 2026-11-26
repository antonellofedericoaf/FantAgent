-- External authentication preserves local IDs, ownership and billing records.
ALTER TABLE saas_users ALTER COLUMN password_hash DROP NOT NULL;
CREATE TABLE user_auth_identities (
    provider TEXT NOT NULL CHECK (provider = 'clerk'),
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (provider, issuer, subject),
    UNIQUE (provider, issuer, user_id)
);
CREATE TABLE auth_link_attempts (
    issuer TEXT NOT NULL,
    subject TEXT NOT NULL,
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    attempts INTEGER NOT NULL DEFAULT 1 CHECK (attempts > 0),
    PRIMARY KEY (issuer, subject)
);
