CREATE TABLE IF NOT EXISTS player_team_seasons (
 id SERIAL PRIMARY KEY,
 player_id INTEGER NOT NULL REFERENCES players(id),
 team_id INTEGER NOT NULL REFERENCES teams(id),
 season VARCHAR(20) NOT NULL,
 source VARCHAR(30) NOT NULL,
 first_seen_on DATE,
 last_seen_on DATE,
 appearances INTEGER NOT NULL DEFAULT 0,
 starts INTEGER NOT NULL DEFAULT 0,
 confidence VARCHAR(20) NOT NULL DEFAULT 'observed',
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT uq_player_team_season UNIQUE (player_id, team_id, season)
);
CREATE INDEX IF NOT EXISTS ix_player_team_seasons_lookup ON player_team_seasons (team_id, season, player_id);
