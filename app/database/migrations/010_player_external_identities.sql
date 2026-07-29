CREATE TABLE IF NOT EXISTS player_external_identities (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    source VARCHAR(30) NOT NULL,
    external_id VARCHAR(100) NOT NULL,
    profile_url VARCHAR(500),
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_player_external_identity UNIQUE (
        source,
        external_id
    ),
    CONSTRAINT uq_player_identity_source UNIQUE (
        player_id,
        source
    )
);

INSERT INTO player_external_identities (
    player_id,
    source,
    external_id
)
SELECT
    id,
    external_source,
    external_id
FROM players
WHERE external_source IS NOT NULL
  AND external_id IS NOT NULL
ON CONFLICT (source, external_id) DO NOTHING;

CREATE INDEX IF NOT EXISTS ix_player_identities_player
    ON player_external_identities (player_id);
