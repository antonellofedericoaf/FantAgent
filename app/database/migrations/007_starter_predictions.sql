CREATE TABLE IF NOT EXISTS starter_predictions (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    season VARCHAR(20),
    competition_scope VARCHAR(30) NOT NULL DEFAULT 'club',
    model_version VARCHAR(50) NOT NULL,
    probability DOUBLE PRECISION NOT NULL,
    base_probability DOUBLE PRECISION NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    sample_size INTEGER NOT NULL,
    availability_status VARCHAR(30),
    generated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_starter_predictions_player_date
    ON starter_predictions (player_id, generated_at);
