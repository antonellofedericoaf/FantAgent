-- Pure results survive midnight; dated availability can expire independently.
ALTER TABLE derived_result_cache ADD COLUMN valid_until TIMESTAMPTZ;
