CREATE TABLE IF NOT EXISTS player_availability_events (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    source VARCHAR(30) NOT NULL DEFAULT 'manual',
    status VARCHAR(30) NOT NULL,
    reason VARCHAR(250),
    start_date VARCHAR(10) NOT NULL,
    end_date VARCHAR(10),
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_availability_event
        UNIQUE (player_id, source, status, start_date, end_date)
);

CREATE INDEX IF NOT EXISTS ix_player_availability_active
ON player_availability_events (player_id, start_date, end_date);

CREATE INDEX IF NOT EXISTS ix_player_availability_status
ON player_availability_events (status);
