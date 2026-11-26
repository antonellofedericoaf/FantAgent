ALTER TABLE vt90_manual_events ADD COLUMN origine TEXT NOT NULL DEFAULT 'admin' CHECK(origine IN ('admin','sofascore'));
ALTER TABLE vt90_manual_events ALTER COLUMN creato_da_id DROP NOT NULL;
ALTER TABLE vt90_manual_events ALTER COLUMN aggiornato_da_id DROP NOT NULL;
ALTER TABLE vt90_manual_events ADD CONSTRAINT manual_event_author CHECK(origine='sofascore' OR creato_da_id IS NOT NULL);
ALTER TABLE vt90_manual_event_audit ALTER COLUMN actor_id DROP NOT NULL;
ALTER TABLE vt90_review_drafts ADD COLUMN applied_automatically BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE vt90_review_round_cache (
 season VARCHAR(9) NOT NULL,round_number INTEGER NOT NULL CHECK(round_number BETWEEN 1 AND 38),
 events JSONB NOT NULL,fetched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(season,round_number)
);
