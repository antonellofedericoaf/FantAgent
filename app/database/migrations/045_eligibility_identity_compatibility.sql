ALTER TABLE player_serie_a_status DROP CONSTRAINT player_serie_a_status_pkey;
ALTER TABLE player_serie_a_status ADD COLUMN id BIGSERIAL PRIMARY KEY;
ALTER TABLE player_serie_a_status ADD CONSTRAINT uq_player_serie_a_status UNIQUE(player_id,season);
