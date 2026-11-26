ALTER TABLE billing_customers ADD COLUMN checkout_offer_code TEXT;
ALTER TABLE billing_customers ADD COLUMN provider_scope TEXT;
CREATE TABLE billing_stripe_products (
 provider_scope TEXT PRIMARY KEY,
 product_id TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE billing_stripe_prices (
 provider_scope TEXT NOT NULL REFERENCES billing_stripe_products(provider_scope),
 offer_code TEXT NOT NULL CHECK(offer_code IN ('monthly','semiannual','annual')),
 price_cents INTEGER NOT NULL CHECK(price_cents>0),
 currency TEXT NOT NULL CHECK(currency='eur'),
 interval_unit TEXT NOT NULL CHECK(interval_unit IN ('month','year')),
 interval_count INTEGER NOT NULL CHECK(interval_count>0),
 price_id TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
 PRIMARY KEY(provider_scope,offer_code,price_cents,currency,interval_unit,interval_count)
);
