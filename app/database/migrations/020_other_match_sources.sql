CREATE TABLE IF NOT EXISTS other_match_sources (
    id SERIAL PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    source_name VARCHAR(100) NOT NULL,
    source_url VARCHAR(1000) NOT NULL,
    source_title VARCHAR(300),
    evidence_text TEXT,
    extracted_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    confidence FLOAT,
    verification_status VARCHAR(20) NOT NULL DEFAULT 'draft',
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_other_match_source_url UNIQUE (match_id, source_url)
);
CREATE INDEX IF NOT EXISTS ix_other_match_sources_match
ON other_match_sources (match_id, verification_status);
