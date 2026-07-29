ALTER TABLE appearances
    ADD COLUMN IF NOT EXISTS played BOOLEAN DEFAULT FALSE;

UPDATE appearances
SET played = (minutes IS NOT NULL);

UPDATE appearances
SET starter = TRUE,
    on_bench = FALSE
WHERE played = TRUE
  AND minutes >= 90
  AND starter IS NULL;
