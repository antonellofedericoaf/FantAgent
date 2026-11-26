-- Display-only source data. No derived vote revisions or VT90 input updates.
CREATE TABLE sofascore_player_advanced (
 season VARCHAR(9) NOT NULL,source_event_id BIGINT NOT NULL,source_player_id BIGINT NOT NULL,
 source_player_name TEXT NOT NULL,source_team TEXT NOT NULL,source_date DATE NOT NULL,
 source_position VARCHAR(2),minutes INTEGER CHECK(minutes BETWEEN 1 AND 120),
 match_id INTEGER REFERENCES matches(id),player_id INTEGER REFERENCES players(id),
 mapping_status TEXT NOT NULL,metrics JSONB NOT NULL CHECK(jsonb_typeof(metrics)='object'),
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(season,source_event_id,source_player_id)
);
CREATE INDEX sofascore_advanced_local ON sofascore_player_advanced(season,player_id,match_id);
CREATE TABLE sofascore_advanced_policy (
 id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK(id),
 start_date DATE NOT NULL DEFAULT ((CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Rome')::date)
);
INSERT INTO sofascore_advanced_policy(id) VALUES(TRUE);
