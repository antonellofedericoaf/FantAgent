-- User-requested page visibility and configurable Basic simulation allowance.
UPDATE plan_settings SET limits = '{"league_simulation":3}'::jsonb || limits,
    revision=revision+1, updated_at=CURRENT_TIMESTAMP WHERE NOT (limits ? 'league_simulation');
UPDATE site_access_settings SET pages=jsonb_set(pages,'{fantacalcio,guest}','true'::jsonb,true),
    revision=revision+1, updated_at=CURRENT_TIMESTAMP;
CREATE TABLE IF NOT EXISTS league_simulation_trial_uses (
    user_id INTEGER NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
    simulation_key TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id,simulation_key)
);
