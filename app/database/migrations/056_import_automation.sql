CREATE TABLE IF NOT EXISTS import_schedules (
    id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    season VARCHAR(9),
    weekdays JSONB NOT NULL,
    times JSONB NOT NULL,
    config JSONB NOT NULL,
    system_key VARCHAR(40) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS import_workflow_runs (
    id VARCHAR(32) PRIMARY KEY,
    schedule_id VARCHAR(32) REFERENCES import_schedules(id),
    slot_key VARCHAR(20),
    season VARCHAR(9) NOT NULL,
    config JSONB NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'queued',
    stages JSONB NOT NULL DEFAULT '[]'::jsonb,
    pid INTEGER,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    message VARCHAR(300),
    UNIQUE(schedule_id, slot_key)
);
CREATE INDEX IF NOT EXISTS import_workflow_runs_recent ON import_workflow_runs(started_at DESC);
