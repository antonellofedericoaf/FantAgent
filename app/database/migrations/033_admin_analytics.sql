ALTER TABLE saas_users ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active';
ALTER TABLE saas_users ADD COLUMN IF NOT EXISTS suspended_at TIMESTAMP;
CREATE TABLE IF NOT EXISTS saas_activity_events (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES saas_users(id) ON DELETE SET NULL,
    session_id VARCHAR(64) NOT NULL,
    path VARCHAR(300) NOT NULL,
    method VARCHAR(10) NOT NULL,
    status_code INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_saas_activity_created ON saas_activity_events(created_at);
CREATE INDEX IF NOT EXISTS idx_saas_activity_user_created ON saas_activity_events(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_saas_activity_path_created ON saas_activity_events(path, created_at);
