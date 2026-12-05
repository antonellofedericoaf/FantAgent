
-- Enforce season boundaries even for operations outside the HTTP service.
CREATE FUNCTION check_league_round_team_scope() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE expected text; actual text;
BEGIN
 SELECT cp.season_id INTO expected FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id WHERE r.id=NEW.round_id;
 IF TG_TABLE_NAME='league_matches' THEN
  SELECT season_id INTO actual FROM league_teams WHERE id=NEW.home_team_id;
  IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Squadra fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
  IF NEW.away_team_id IS NOT NULL THEN
   SELECT season_id INTO actual FROM league_teams WHERE id=NEW.away_team_id;
   IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Avversario fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
  END IF;
 ELSE
  SELECT season_id INTO actual FROM league_teams WHERE id=NEW.team_id;
  IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'Squadra fuori dalla stagione della competizione' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_match_scope BEFORE INSERT OR UPDATE ON league_matches
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE TRIGGER league_lineup_scope BEFORE INSERT OR UPDATE ON league_lineups
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE TRIGGER league_result_scope BEFORE INSERT OR UPDATE ON league_results
 FOR EACH ROW EXECUTE FUNCTION check_league_round_team_scope();
CREATE FUNCTION check_active_league_teams() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE sid text; state text; mode text; cap integer; cnt integer; invalid boolean;
BEGIN
 IF TG_TABLE_NAME='league_seasons' THEN sid=NEW.id; ELSE sid=NEW.season_id; END IF;
 SELECT status,settings->>'game_mode',max_teams INTO state,mode,cap FROM league_seasons WHERE id=sid;
 IF state='ACTIVE' THEN
  SELECT count(*) INTO cnt FROM league_teams WHERE season_id=sid;
  IF cnt<2 OR cnt>cap THEN RAISE EXCEPTION 'Numero squadre non valido per la stagione attiva' USING ERRCODE='23514'; END IF;
  SELECT EXISTS(
   SELECT t.id FROM league_teams t LEFT JOIN league_rosters r ON r.team_id=t.id AND r.released_at IS NULL
   WHERE t.season_id=sid GROUP BY t.id
   HAVING count(r.id)<>25 OR count(r.id) FILTER(WHERE r.role='P')<>3
    OR (mode='classic' AND (count(r.id) FILTER(WHERE r.role='D')<>8
     OR count(r.id) FILTER(WHERE r.role='C')<>8 OR count(r.id) FILTER(WHERE r.role='A')<>6))
  ) INTO invalid;
  IF invalid THEN RAISE EXCEPTION 'Rose incomplete: servono 25 calciatori per squadra' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER league_active_integrity AFTER INSERT OR UPDATE ON league_seasons
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_active_league_teams();
CREATE CONSTRAINT TRIGGER league_team_integrity AFTER INSERT OR UPDATE ON league_teams
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_active_league_teams();
CREATE FUNCTION check_league_trade_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM league_teams WHERE id=NEW.proposer_team_id AND season_id=NEW.season_id)
 OR NOT EXISTS(SELECT 1 FROM league_teams WHERE id=NEW.receiver_team_id AND season_id=NEW.season_id)
 THEN RAISE EXCEPTION 'Scambio tra stagioni diverse non consentito' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER league_trade_scope BEFORE INSERT OR UPDATE ON league_trades FOR EACH ROW EXECUTE FUNCTION check_league_trade_scope();
CREATE INDEX league_publications_publisher ON vt90_publications(published_by);
CREATE INDEX league_lineup_round ON league_lineups(round_id);
CREATE INDEX league_trade_season ON league_trades(season_id,status);
