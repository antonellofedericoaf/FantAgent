CREATE UNIQUE INDEX IF NOT EXISTS uq_players_source_external_id
    ON players (external_source, external_id)
    WHERE external_source IS NOT NULL
      AND external_id IS NOT NULL;
