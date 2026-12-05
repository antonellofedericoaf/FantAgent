-- Retry metadata only; missing Diretta votes never create VT90 S.V. records.
CREATE TABLE IF NOT EXISTS diretta_rating_checks (
    season VARCHAR(20) NOT NULL,
    team_key VARCHAR(200) NOT NULL,
    external_match_id VARCHAR(100) NOT NULL,
    input_hash VARCHAR(64) NOT NULL,
    status VARCHAR(30) NOT NULL CHECK (status IN ('rated','unavailable','incomplete','error')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    checked_at TIMESTAMPTZ NOT NULL,
    next_check_at TIMESTAMPTZ NOT NULL,
    checked_players INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season,team_key,external_match_id)
);
