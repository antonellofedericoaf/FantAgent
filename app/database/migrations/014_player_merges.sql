CREATE TABLE IF NOT EXISTS player_merges (
    id SERIAL PRIMARY KEY,
    source_player_id INTEGER NOT NULL REFERENCES players(id),
    target_player_id INTEGER NOT NULL REFERENCES players(id),
    reason VARCHAR(100) NOT NULL,
    details JSON,
    merged_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_merge_source UNIQUE (source_player_id)
);

CREATE INDEX IF NOT EXISTS ix_player_merge_target
ON player_merges (target_player_id);
