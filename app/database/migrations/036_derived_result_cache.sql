-- Cache only derived football data, with invalidation on source-table changes.
CREATE TABLE derived_result_cache (
 cache_key TEXT PRIMARY KEY, data_version TEXT NOT NULL, valid_on DATE NOT NULL,
 payload JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE derived_data_revisions (
 table_name TEXT PRIMARY KEY, revision BIGINT NOT NULL DEFAULT 0, last_transaction BIGINT
);
CREATE OR REPLACE FUNCTION mark_derived_data_changed() RETURNS trigger AS $$
BEGIN
 UPDATE derived_data_revisions SET revision = revision + 1, last_transaction = txid_current()
 WHERE table_name = TG_TABLE_NAME AND last_transaction IS DISTINCT FROM txid_current();
 RETURN NULL;
END;
$$ LANGUAGE plpgsql;
DO $$
DECLARE source_table TEXT;
BEGIN
 FOREACH source_table IN ARRAY ARRAY[
  'teams','players','player_external_identities','player_team_memberships',
  'player_team_seasons','player_tactical_profiles','matches','appearances',
  'appearance_advanced_stats','match_team_lineups','player_stats','player_injuries',
  'player_availability_events','player_suspensions','other_match_sources',
  'fantacalcio_import_runs','fantacalcio_quotation_snapshots','fantacalcio_stat_snapshots'
 ] LOOP
  IF to_regclass(source_table) IS NOT NULL THEN
   INSERT INTO derived_data_revisions(table_name) VALUES(source_table) ON CONFLICT DO NOTHING;
   EXECUTE format('CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON %%I FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed()', source_table);
  END IF;
 END LOOP;
END;
$$;
