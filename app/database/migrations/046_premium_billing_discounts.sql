ALTER TABLE plan_settings
 ADD COLUMN semiannual_discount_percent INTEGER NOT NULL DEFAULT 30 CHECK(semiannual_discount_percent BETWEEN 0 AND 99),
 ADD COLUMN annual_discount_percent INTEGER NOT NULL DEFAULT 60 CHECK(annual_discount_percent BETWEEN 0 AND 99);
ALTER TABLE plan_settings ALTER COLUMN price_cents SET DEFAULT 299;
UPDATE plan_settings SET price_cents=CASE WHEN price_cents=899 AND updated_by IS NULL AND revision=1 THEN 299 ELSE price_cents END,
 revision=revision+1,updated_at=NOW() WHERE id=1;
