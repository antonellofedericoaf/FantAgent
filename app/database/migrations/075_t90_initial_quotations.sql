-- Initial-price experiments have their own storage and never alter current game prices.
CREATE TABLE t90_historical_responses (
 api_player_id INTEGER NOT NULL,
 season_year INTEGER NOT NULL,
 payload JSONB NOT NULL,
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(api_player_id,season_year)
);
CREATE TABLE t90_historical_leagues (
 league_id INTEGER NOT NULL,
 season_year INTEGER NOT NULL,
 payload JSONB NOT NULL,
 fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season_year)
);
CREATE TABLE t90_initial_quotations (
 league_id INTEGER NOT NULL CHECK(league_id IN(39,135,140)),
 season TEXT NOT NULL,
 player_id INTEGER NOT NULL,
 generated_price INTEGER CHECK(generated_price BETWEEN 1 AND 35),
 manual_price INTEGER CHECK(manual_price BETWEEN 1 AND 60),
 is_locked BOOLEAN NOT NULL DEFAULT false,
 manual_reason TEXT,
 manual_actor_id INTEGER,
 revision INTEGER NOT NULL DEFAULT 1,
 model_version TEXT NOT NULL,
 features JSONB NOT NULL,
 calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season,player_id),
 CHECK(is_locked=(manual_price IS NOT NULL))
);
CREATE TABLE t90_initial_quotation_changes (
 id BIGSERIAL PRIMARY KEY,
 league_id INTEGER NOT NULL,
 season TEXT NOT NULL,
 player_id INTEGER NOT NULL,
 actor_id INTEGER NOT NULL,
 previous_price INTEGER,
 new_price INTEGER,
 previous_manual_price INTEGER,
 new_manual_price INTEGER,
 reason TEXT NOT NULL,
 revision INTEGER NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 FOREIGN KEY(league_id,season,player_id) REFERENCES t90_initial_quotations(league_id,season,player_id)
);
