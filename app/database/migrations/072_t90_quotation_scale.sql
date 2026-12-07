-- Add the Serie A comparison sandbox; imported prices remain read-only.
ALTER TABLE t90_competition_quotations DROP CONSTRAINT t90_competition_quotations_league_id_check;
ALTER TABLE t90_competition_quotations ADD CHECK(league_id IN(39,135,140));
ALTER TABLE t90_competition_quotations DROP CONSTRAINT t90_competition_quotations_generated_price_check;
ALTER TABLE t90_competition_quotations DROP CONSTRAINT t90_competition_quotations_manual_price_check;
ALTER TABLE t90_competition_quotations ADD CHECK(generated_price BETWEEN 1 AND 60);
ALTER TABLE t90_competition_quotations ADD CHECK(manual_price BETWEEN 1 AND 60);
-- Unresolved identities have no computed price, rather than a fictitious bargain at 1.
ALTER TABLE t90_competition_quotations ALTER COLUMN generated_price DROP NOT NULL;
ALTER TABLE t90_competition_quotation_changes ALTER COLUMN previous_price DROP NOT NULL;
ALTER TABLE t90_competition_quotation_changes ALTER COLUMN new_price DROP NOT NULL;
