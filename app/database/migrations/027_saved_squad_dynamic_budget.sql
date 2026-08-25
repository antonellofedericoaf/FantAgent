ALTER TABLE fantasy_saved_squads
    ADD COLUMN IF NOT EXISTS cash_credits INTEGER;

UPDATE fantasy_saved_squads s
SET cash_credits = GREATEST(
    s.initial_budget - COALESCE((
        SELECT SUM(m.acquisition_price)
        FROM fantasy_saved_squad_members m
        WHERE m.squad_id = s.id AND m.removed_at IS NULL
    ), 0),
    0
)
WHERE s.cash_credits IS NULL;

ALTER TABLE fantasy_saved_squads
    ALTER COLUMN cash_credits SET DEFAULT 0,
    ALTER COLUMN cash_credits SET NOT NULL;

ALTER TABLE fantasy_saved_squads
    DROP CONSTRAINT IF EXISTS ck_fantasy_saved_squads_cash_credits;
ALTER TABLE fantasy_saved_squads
    ADD CONSTRAINT ck_fantasy_saved_squads_cash_credits
    CHECK (cash_credits >= 0);
