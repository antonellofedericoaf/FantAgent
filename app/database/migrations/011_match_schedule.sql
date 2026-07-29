ALTER TABLE matches
    ADD COLUMN IF NOT EXISTS kickoff_at VARCHAR(40);

ALTER TABLE matches
    ADD COLUMN IF NOT EXISTS status VARCHAR(20)
    NOT NULL DEFAULT 'completed';

UPDATE matches
SET status = 'completed'
WHERE status IS NULL;
