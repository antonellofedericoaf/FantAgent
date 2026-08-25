CREATE TABLE IF NOT EXISTS prediction_evaluations (
    id SERIAL PRIMARY KEY,
    prediction_run_id INTEGER NOT NULL
        REFERENCES prediction_runs(id),
    target_match_id INTEGER NOT NULL REFERENCES matches(id),
    predictions INTEGER NOT NULL,
    evaluated INTEGER NOT NULL,
    coverage FLOAT NOT NULL,
    accuracy FLOAT,
    brier_score FLOAT,
    evaluated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_prediction_evaluation_run
        UNIQUE (prediction_run_id)
);

CREATE INDEX IF NOT EXISTS ix_prediction_evaluations_match
ON prediction_evaluations (target_match_id);
