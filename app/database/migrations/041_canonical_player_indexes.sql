CREATE INDEX IF NOT EXISTS ix_player_merges_target ON player_merges(target_player_id);
CREATE INDEX IF NOT EXISTS ix_api_football_local_player ON api_football_datasets(local_player_id,season,kind) WHERE local_player_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_api_football_local_team ON api_football_datasets(local_team_id,season,kind) WHERE local_team_id IS NOT NULL;
