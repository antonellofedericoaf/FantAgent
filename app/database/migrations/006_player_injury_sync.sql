ALTER TABLE players
    ADD COLUMN IF NOT EXISTS injuries_checked_at TIMESTAMP;
