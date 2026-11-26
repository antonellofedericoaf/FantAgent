CREATE TABLE vt90_manual_events (
 id BIGSERIAL PRIMARY KEY,
 id_partita INTEGER NOT NULL REFERENCES matches(id),
 id_giocatore INTEGER NOT NULL REFERENCES players(id),
 codice_evento TEXT NOT NULL CHECK (codice_evento IN ('ERR_PORTIERE_GOL','ERR_MOVIMENTO_GOL','ERR_NON_GOL','GOL_SBAGLIATO_CLAM','RIGORE_CAUSATO_GOL','RIGORE_CAUSATO_NO_GOL','ESPULSIONE_CLAMOROSA','SALVATAGGIO_MIRACOLO')),
 gravita TEXT NOT NULL DEFAULT 'GRAVE' CHECK (gravita IN ('GRAVE','GRAVISSIMO')),
 note_opzionali TEXT CHECK (note_opzionali IS NULL OR length(note_opzionali)<=2000),
 request_id VARCHAR(36) NOT NULL UNIQUE,
 revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0),
 creato_da_id INTEGER NOT NULL REFERENCES saas_users(id),
 aggiornato_da_id INTEGER NOT NULL REFERENCES saas_users(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 deleted_at TIMESTAMPTZ
);
CREATE INDEX vt90_manual_events_active_match_player ON vt90_manual_events(id_partita,id_giocatore) WHERE deleted_at IS NULL;
CREATE TABLE vt90_manual_event_audit (
 id BIGSERIAL PRIMARY KEY, event_id BIGINT NOT NULL REFERENCES vt90_manual_events(id),
 actor_id INTEGER NOT NULL REFERENCES saas_users(id),
 action TEXT NOT NULL CHECK(action IN ('create','update','delete')),
 before_data JSONB, after_data JSONB,
 created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX vt90_manual_event_audit_event ON vt90_manual_event_audit(event_id,id DESC);
INSERT INTO derived_data_revisions(table_name) VALUES('vt90_manual_events') ON CONFLICT DO NOTHING;
CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON vt90_manual_events
 FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed();
