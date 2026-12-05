-- Only daily aggregate usage; no API keys, URLs, query strings or player data.
CREATE TABLE api_football_daily_usage (
 day date PRIMARY KEY, used integer NOT NULL DEFAULT 0 CHECK(used>=0),
 pending integer NOT NULL DEFAULT 0 CHECK(pending>=0),
 provider_limit integer, provider_remaining integer,
 updated_at timestamptz NOT NULL DEFAULT now());
-- Account for requests made before this guard was installed, using provider counters.
INSERT INTO api_football_daily_usage(day,used,pending,provider_limit,provider_remaining)
 SELECT (now() AT TIME ZONE 'UTC')::date,
 GREATEST(COALESCE(sum(requests_made),0),COALESCE(max(7500-requests_remaining),0)),0,7500,min(requests_remaining)
 FROM api_football_bulk_runs WHERE started_at>=(date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')
 ON CONFLICT(day) DO NOTHING;
