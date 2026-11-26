-- Existing pro/premium plans remain explicit administrator grants.
UPDATE saas_users SET plan = 'basic' WHERE plan = 'scout';
ALTER TABLE saas_users ALTER COLUMN plan SET DEFAULT 'basic';
CREATE TABLE IF NOT EXISTS billing_customers (
    user_id INTEGER PRIMARY KEY REFERENCES saas_users(id) ON DELETE CASCADE,
    customer_id TEXT NOT NULL UNIQUE,
    subscription_id TEXT UNIQUE,
    subscription_status TEXT,
    current_period_end TIMESTAMPTZ,
    cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS entitlement_daily_usage (
    user_id INTEGER NOT NULL REFERENCES saas_users(id) ON DELETE CASCADE,
    usage_day DATE NOT NULL,
    feature TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0 CHECK (used >= 0),
    PRIMARY KEY (user_id, usage_day, feature)
);
CREATE TABLE IF NOT EXISTS billing_webhook_events (
    event_id TEXT PRIMARY KEY,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE billing_customers ADD COLUMN IF NOT EXISTS checkout_session_id TEXT;
ALTER TABLE billing_customers ADD COLUMN IF NOT EXISTS checkout_session_url TEXT;
ALTER TABLE billing_customers ADD COLUMN IF NOT EXISTS checkout_expires_at BIGINT;
