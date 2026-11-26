-- Optional archived metrics now feed the bounded v4 VT90 engine.
INSERT INTO derived_data_revisions(table_name)
 VALUES ('sofascore_player_advanced'),('sofascore_advanced_policy') ON CONFLICT DO NOTHING;
CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON sofascore_player_advanced
 FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed();
CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON sofascore_advanced_policy
 FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed();
