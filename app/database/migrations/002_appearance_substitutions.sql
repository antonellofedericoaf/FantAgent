ALTER TABLE appearances
    ADD COLUMN IF NOT EXISTS substituted_in_minute INTEGER,
    ADD COLUMN IF NOT EXISTS substituted_out_minute INTEGER;
