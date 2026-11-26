CREATE TABLE vt90_review_drafts (
 id BIGSERIAL PRIMARY KEY,source_key TEXT NOT NULL UNIQUE,
 season VARCHAR(9) NOT NULL,round_number INTEGER NOT NULL CHECK(round_number BETWEEN 1 AND 38),
 source_event_id BIGINT NOT NULL,source_player_id BIGINT NOT NULL,
 source_player_name TEXT NOT NULL,source_team TEXT NOT NULL,source_home TEXT NOT NULL,source_away TEXT NOT NULL,source_date DATE NOT NULL,
 stat_key TEXT NOT NULL,occurrence INTEGER NOT NULL CHECK(occurrence>0),raw_count INTEGER NOT NULL CHECK(raw_count>0),
 suggested_code TEXT,gravita TEXT NOT NULL DEFAULT 'GRAVE' CHECK(gravita IN ('GRAVE','GRAVISSIMO')),
 id_partita INTEGER REFERENCES matches(id),id_giocatore INTEGER REFERENCES players(id),mapping_status TEXT NOT NULL,
 raw_details JSONB NOT NULL,status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','dismissed','withdrawn')),
 revision INTEGER NOT NULL DEFAULT 1,manual_event_id BIGINT UNIQUE REFERENCES vt90_manual_events(id),
 reviewed_by INTEGER REFERENCES saas_users(id),reviewed_at TIMESTAMPTZ,
 source_changed BOOLEAN NOT NULL DEFAULT FALSE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX vt90_review_drafts_queue ON vt90_review_drafts(season,round_number,status);
CREATE TABLE vt90_review_fixture_cache (
 source_event_id BIGINT PRIMARY KEY,season VARCHAR(9) NOT NULL,facts JSONB NOT NULL,
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE vt90_review_import_runs (
 id VARCHAR(36) PRIMARY KEY,season VARCHAR(9) NOT NULL,round_number INTEGER,
 status TEXT NOT NULL,summary JSONB NOT NULL DEFAULT '{}',error_code TEXT,
 started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,finished_at TIMESTAMPTZ
);
CREATE TABLE vt90_sofa_player_links (
 source_player_id BIGINT PRIMARY KEY,player_id INTEGER NOT NULL REFERENCES players(id),
 confirmed_by INTEGER NOT NULL REFERENCES saas_users(id),confirmed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE vt90_sofa_fixture_links (
 source_event_id BIGINT PRIMARY KEY,match_id INTEGER NOT NULL REFERENCES matches(id),
 confirmed_by INTEGER NOT NULL REFERENCES saas_users(id),confirmed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Pending suggestions do not invalidate votes. Only approval creates a manual event.
