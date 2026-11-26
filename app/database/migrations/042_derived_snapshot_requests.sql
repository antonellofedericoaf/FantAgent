-- Durable requests contain only canonical football parameters, never user/account data.
ALTER TABLE derived_result_cache ADD COLUMN IF NOT EXISTS namespace TEXT;
ALTER TABLE derived_result_cache ADD COLUMN IF NOT EXISTS parameters JSONB;
ALTER TABLE derived_result_cache ADD COLUMN IF NOT EXISTS model_version TEXT;
CREATE TABLE derived_snapshot_requests (
 cache_key TEXT PRIMARY KEY,
 namespace TEXT NOT NULL,
 parameters JSONB NOT NULL,
 data_version TEXT NOT NULL,
 requested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 attempts INTEGER NOT NULL DEFAULT 0,
 last_attempt_at TIMESTAMPTZ,
 error_code TEXT
);
CREATE INDEX derived_snapshot_requests_pending ON derived_snapshot_requests(requested_at);
