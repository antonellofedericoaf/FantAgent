CREATE TABLE IF NOT EXISTS prediction_runs (
    id SERIAL PRIMARY KEY,
    team_id INTEGER NOT NULL REFERENCES teams(id),
    season VARCHAR(20),
    competition_scope VARCHAR(30) NOT NULL DEFAULT 'club',
    model_version VARCHAR(50) NOT NULL,
    target_match_id INTEGER REFERENCES matches(id),
    generated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE starter_predictions
    ADD COLUMN IF NOT EXISTS prediction_run_id INTEGER
    REFERENCES prediction_runs(id);

CREATE INDEX IF NOT EXISTS ix_prediction_runs_team_date
    ON prediction_runs (team_id, generated_at);
