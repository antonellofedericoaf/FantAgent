-- Provider omissions must stay NULL, including registered players with no minutes.
ALTER TABLE player_external_season_stats ALTER COLUMN appearances DROP NOT NULL;
ALTER TABLE player_external_season_stats ALTER COLUMN starts DROP NOT NULL;
ALTER TABLE player_external_season_stats ALTER COLUMN minutes DROP NOT NULL;
ALTER TABLE player_external_season_stats ALTER COLUMN goals DROP NOT NULL;
ALTER TABLE player_external_season_stats ALTER COLUMN assists DROP NOT NULL;
ALTER TABLE player_external_season_stats ALTER COLUMN average_rating DROP NOT NULL;
