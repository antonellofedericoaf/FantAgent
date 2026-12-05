
ALTER TABLE league_teams ADD COLUMN assignment_revision integer NOT NULL DEFAULT 0;
CREATE TABLE league_team_invitations (
 id text PRIMARY KEY, season_id text NOT NULL REFERENCES league_seasons(id),
 team_id text NOT NULL, recipient_email text NOT NULL CHECK(length(recipient_email)<=320),
 email_key text NOT NULL, expected_user_id integer REFERENCES saas_users(id),
 assignment_revision integer NOT NULL, created_by integer NOT NULL REFERENCES saas_users(id),
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN('PENDING','ACCEPTED','DECLINED','REVOKED')),
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL DEFAULT now()+interval '7 days',
 resolved_at timestamptz, resolved_by integer REFERENCES saas_users(id),
 delivery_status text NOT NULL DEFAULT 'not_sent' CHECK(delivery_status IN('not_sent','smtp','not_configured','failed')),
 FOREIGN KEY(team_id,season_id) REFERENCES league_teams(id,season_id));
CREATE UNIQUE INDEX league_team_pending_invite ON league_team_invitations(team_id) WHERE status='PENDING';
CREATE INDEX league_team_invite_inbox ON league_team_invitations(email_key,status,expires_at);
