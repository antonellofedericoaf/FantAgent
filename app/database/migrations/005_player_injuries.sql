CREATE TABLE IF NOT EXISTS player_injuries (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    source VARCHAR(30) NOT NULL DEFAULT 'diretta',
    start_date VARCHAR(10) NOT NULL,
    end_date VARCHAR(10),
    injury_type VARCHAR(200) NOT NULL,
    collected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_injuries_natural_key UNIQUE (
        player_id,
        source,
        start_date,
        end_date,
        injury_type
    )
);
