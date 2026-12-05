-- Restoring an older source state creates a new, traceable publication revision.
ALTER TABLE vt90_publications DROP CONSTRAINT IF EXISTS vt90_publications_match_id_source_fingerprint_key;
