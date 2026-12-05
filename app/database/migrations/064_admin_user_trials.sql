
ALTER TABLE saas_users ADD COLUMN IF NOT EXISTS admin_revision integer NOT NULL DEFAULT 0;
ALTER TABLE premium_trials ADD COLUMN IF NOT EXISTS revoked_at timestamptz;
ALTER TABLE premium_trials ADD COLUMN IF NOT EXISTS revoked_by integer REFERENCES saas_users(id) ON DELETE SET NULL;
CREATE TABLE admin_user_audit (
 id bigserial PRIMARY KEY, target_user_id integer NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
 actor_user_id integer REFERENCES saas_users(id) ON DELETE SET NULL, action text NOT NULL,
 before_data jsonb NOT NULL, after_data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX admin_user_audit_target ON admin_user_audit(target_user_id,id DESC);
