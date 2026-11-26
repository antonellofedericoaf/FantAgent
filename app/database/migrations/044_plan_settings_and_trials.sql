CREATE TABLE plan_settings (
 id INTEGER PRIMARY KEY CHECK(id=1),
 price_cents INTEGER NOT NULL DEFAULT 899 CHECK(price_cents BETWEEN 1 AND 100000),
 limits JSONB NOT NULL DEFAULT '{"analysis":3,"player_form":7,"deals":7,"probable_lineups":1,"squad_create":1,"squad_save":1,"squad_evaluate":1,"squad_advice":1}',
 revision INTEGER NOT NULL DEFAULT 1,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 updated_by INTEGER REFERENCES saas_users(id)
);
INSERT INTO plan_settings(id) VALUES(1);
CREATE TABLE entitlement_lifetime_usage (
 user_id INTEGER NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
 feature TEXT NOT NULL CHECK(feature IN ('squad_create','squad_save','squad_evaluate','squad_advice')),
 used INTEGER NOT NULL CHECK(used>=0),PRIMARY KEY(user_id,feature)
);
ALTER TABLE billing_customers ADD COLUMN checkout_plan_revision INTEGER;
CREATE TABLE player_serie_a_status (
 player_id INTEGER NOT NULL REFERENCES players(id),season TEXT NOT NULL,
 eligible BOOLEAN, reason TEXT NOT NULL,team_id INTEGER REFERENCES teams(id),
 checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),evidence JSONB NOT NULL DEFAULT '{}',
 PRIMARY KEY(player_id,season)
);
CREATE OR REPLACE FUNCTION invalidate_serie_a_status() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO derived_data_revisions(table_name,revision) VALUES('player_serie_a_status',1)
 ON CONFLICT(table_name) DO UPDATE SET revision=derived_data_revisions.revision+1;
 RETURN NULL;
END $$;
CREATE TRIGGER player_serie_a_status_revision AFTER INSERT OR UPDATE OR DELETE ON player_serie_a_status
 FOR EACH STATEMENT EXECUTE FUNCTION invalidate_serie_a_status();
