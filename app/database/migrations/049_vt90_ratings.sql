-- Derived and versioned individual ratings; source appearances remain untouched.
CREATE TABLE IF NOT EXISTS vt90_ratings (
    appearance_id INTEGER PRIMARY KEY REFERENCES appearances(id) ON DELETE CASCADE,
    model_version VARCHAR(80) NOT NULL,
    data_version VARCHAR(64) NOT NULL,
    input_hash VARCHAR(64) NOT NULL,
    vt90 DOUBLE PRECISION,
    vt90_calibrated DOUBLE PRECISION,
    fvt90 DOUBLE PRECISION,
    fvt90_calibrated DOUBLE PRECISION,
    coverage DOUBLE PRECISION NOT NULL DEFAULT 0,
    input_data JSONB NOT NULL,
    breakdown JSONB NOT NULL,
    fantasy_breakdown JSONB NOT NULL,
    context JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (vt90 IS NULL OR vt90 BETWEEN 1 AND 10),
    CHECK (vt90_calibrated IS NULL OR vt90_calibrated BETWEEN 1 AND 10),
    CHECK (coverage BETWEEN 0 AND 1)
);
CREATE INDEX IF NOT EXISTS idx_vt90_ratings_version ON vt90_ratings(model_version,data_version);
-- No source-revision trigger: derived writes must not invalidate their inputs.
