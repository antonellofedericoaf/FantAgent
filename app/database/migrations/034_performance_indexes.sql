CREATE INDEX IF NOT EXISTS ix_fc_import_runs_type_season_date
    ON fantacalcio_import_runs (data_type, season, captured_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS ix_fc_quotes_run_player_name
    ON fantacalcio_quotation_snapshots (run_id, player_name);
CREATE INDEX IF NOT EXISTS ix_fc_stats_run_player_name
    ON fantacalcio_stat_snapshots (run_id, player_name);
CREATE INDEX IF NOT EXISTS ix_appearances_player_match
    ON appearances (player_id, match_id);
CREATE INDEX IF NOT EXISTS ix_matches_season_status_kickoff
    ON matches (football_season, status, kickoff_at DESC);
CREATE INDEX IF NOT EXISTS ix_player_team_seasons_team_dates
    ON player_team_seasons (team_id, first_seen_on, last_seen_on);
