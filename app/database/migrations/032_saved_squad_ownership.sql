ALTER TABLE fantasy_saved_squads
    ADD COLUMN IF NOT EXISTS owner_user_id INTEGER REFERENCES saas_users(id) ON DELETE CASCADE;
UPDATE fantasy_saved_squads
SET owner_user_id = (SELECT id FROM saas_users WHERE role = 'admin' ORDER BY id LIMIT 1)
WHERE owner_user_id IS NULL;
ALTER TABLE fantasy_saved_squads DROP CONSTRAINT IF EXISTS uq_fantasy_saved_squad;
CREATE UNIQUE INDEX IF NOT EXISTS uq_fantasy_saved_squad_owner
ON fantasy_saved_squads (owner_user_id, league_name, team_name, season);
