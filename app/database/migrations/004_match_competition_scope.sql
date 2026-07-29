ALTER TABLE matches
    ADD COLUMN IF NOT EXISTS competition_scope VARCHAR(30)
    DEFAULT 'club';

UPDATE matches
SET competition_scope = CASE
    WHEN LOWER(COALESCE(competition, '')) LIKE '%%mondiali%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%europei%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%nations league%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%qualificazioni%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%amichevoli internazionali%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%copa america%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%coppa d''africa%%'
      OR LOWER(COALESCE(competition, '')) LIKE '%%coppa d''asia%%'
    THEN 'national'
    ELSE 'club'
END;
