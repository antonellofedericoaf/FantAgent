CREATE TABLE api_football_roster_changes (
 id BIGSERIAL PRIMARY KEY,season TEXT NOT NULL,external_player_id INTEGER NOT NULL,
 player_id INTEGER NOT NULL REFERENCES players(id),old_team_id INTEGER REFERENCES teams(id),
 new_team_id INTEGER NOT NULL REFERENCES teams(id),old_status TEXT,new_status TEXT NOT NULL,
 snapshot_key TEXT NOT NULL REFERENCES api_football_responses(request_key),
 snapshot_fetched_at TIMESTAMPTZ NOT NULL,changed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
