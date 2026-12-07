-- Trigger checks must retain Premier scope even for explicitly schema-qualified maintenance.
DO $$
DECLARE f record;
BEGIN
 FOR f IN SELECT p.proname,pg_get_function_identity_arguments(p.oid) AS args
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='t90_premier_game'
 LOOP
  EXECUTE 'ALTER FUNCTION '||quote_ident('t90_premier_game')||'.'||quote_ident(f.proname)||
   '('||f.args||') SET search_path TO '||quote_ident('t90_premier_game')||',public';
 END LOOP;
END $$;
-- These identities come from the provider, never from the Serie A ID sequences.
ALTER TABLE t90_premier_game.teams ALTER COLUMN id DROP DEFAULT;
ALTER TABLE t90_premier_game.players ALTER COLUMN id DROP DEFAULT;
ALTER TABLE t90_premier_game.matches ALTER COLUMN id DROP DEFAULT;
