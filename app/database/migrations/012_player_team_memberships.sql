CREATE TABLE IF NOT EXISTS player_team_memberships (
    id SERIAL PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id),
    team_id INTEGER NOT NULL REFERENCES teams(id),
    source VARCHAR(30) NOT NULL,
    first_seen_on DATE NOT NULL DEFAULT CURRENT_DATE,
    last_seen_on DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    transfer_type VARCHAR(30),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS
    uq_player_team_membership_active
ON player_team_memberships (player_id, source)
WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS
    ix_player_team_membership_history
ON player_team_memberships (
    player_id,
    team_id,
    first_seen_on
);

INSERT INTO player_team_memberships (
    player_id,
    team_id,
    source,
    first_seen_on,
    is_active
)
SELECT
    player.id,
    player.team_id,
    player.external_source,
    CURRENT_DATE,
    TRUE
FROM players AS player
WHERE player.team_id IS NOT NULL
  AND player.external_source IS NOT NULL
  AND player.external_id IS NOT NULL
  AND player.status = 'ACTIVE'
  AND NOT EXISTS (
      SELECT 1
      FROM player_team_memberships AS membership
      WHERE membership.player_id = player.id
        AND membership.source = player.external_source
        AND membership.is_active = TRUE
  );
