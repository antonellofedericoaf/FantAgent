ALTER TABLE other_match_sources
ADD COLUMN IF NOT EXISTS comparison_data JSONB NOT NULL DEFAULT '{}'::jsonb,
ADD COLUMN IF NOT EXISTS promoted_at TIMESTAMP,
ADD COLUMN IF NOT EXISTS promotion_result JSONB;
