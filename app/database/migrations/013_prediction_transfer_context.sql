ALTER TABLE starter_predictions
    ADD COLUMN IF NOT EXISTS transfer_context VARCHAR(30);

ALTER TABLE starter_predictions
    ADD COLUMN IF NOT EXISTS current_team_sample_size INTEGER;

ALTER TABLE starter_predictions
    ADD COLUMN IF NOT EXISTS previous_team_sample_size INTEGER;
