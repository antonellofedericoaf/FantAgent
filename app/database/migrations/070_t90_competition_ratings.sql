-- Pure VT90 previews for the isolated foreign archive; no official league publications.
CREATE TABLE t90_competition_ratings (
 league_id INTEGER NOT NULL CHECK(league_id IN (39,140)),
 season TEXT NOT NULL,
 fixture_id INTEGER NOT NULL,
 player_id INTEGER NOT NULL,
 team_id INTEGER NOT NULL,
 model_version TEXT NOT NULL,
 source_hash TEXT NOT NULL,
 vt90 NUMERIC CHECK(vt90 BETWEEN 0 AND 10),
 minutes INTEGER,
 appearance TEXT NOT NULL CHECK(appearance IN ('played','sv','not_available')),
 sv_reason TEXT,
 coverage DOUBLE PRECISION,
 fantasy_vote NUMERIC,
 fantasy_breakdown JSONB NOT NULL,
 input_data JSONB NOT NULL,
 breakdown JSONB NOT NULL,
 calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season,fixture_id,player_id)
);
CREATE INDEX t90_competition_rating_players ON t90_competition_ratings(league_id,season,player_id);

-- Draft quotations exclusively for T90 Leagues; never used by the legacy app.
CREATE TABLE t90_competition_quotations (
 league_id INTEGER NOT NULL CHECK(league_id IN (39,140)),
 season TEXT NOT NULL,
 player_id INTEGER NOT NULL,
 model_version TEXT NOT NULL,
 source_hash TEXT NOT NULL,
 generated_price INTEGER NOT NULL CHECK(generated_price BETWEEN 1 AND 200),
 manual_price INTEGER CHECK(manual_price BETWEEN 1 AND 200),
 manual_reason TEXT,
 manual_actor_id INTEGER,
 features JSONB NOT NULL,
 revision INTEGER NOT NULL DEFAULT 1,
 calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 PRIMARY KEY(league_id,season,player_id)
);
CREATE TABLE t90_competition_quotation_changes (
 id BIGSERIAL PRIMARY KEY,
 league_id INTEGER NOT NULL,
 season TEXT NOT NULL,
 player_id INTEGER NOT NULL,
 actor_id INTEGER NOT NULL,
 previous_price INTEGER NOT NULL,
 new_price INTEGER NOT NULL,
 previous_manual_price INTEGER,
 new_manual_price INTEGER,
 reason TEXT NOT NULL,
 revision INTEGER NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 FOREIGN KEY(league_id,season,player_id)
  REFERENCES t90_competition_quotations(league_id,season,player_id)
);
