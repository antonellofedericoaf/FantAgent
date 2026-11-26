-- Retire source-counter special events without deleting the evidence or audit.
-- Manual edits remain authoritative. AUTO_OPTA is only for supported source events.
ALTER TABLE vt90_manual_events DROP CONSTRAINT vt90_manual_events_gravita_check;
ALTER TABLE vt90_manual_events ADD CONSTRAINT vt90_manual_events_gravita_check
 CHECK(gravita IN ('AUTO_OPTA','GRAVE','GRAVISSIMO'));
ALTER TABLE vt90_review_drafts DROP CONSTRAINT vt90_review_drafts_gravita_check;
ALTER TABLE vt90_review_drafts ADD CONSTRAINT vt90_review_drafts_gravita_check
 CHECK(gravita IN ('AUTO_OPTA','GRAVE','GRAVISSIMO'));

-- Preserve explicit post-import edits; initial bulk approval is source evidence only.
CREATE TEMP TABLE vt90_policy_protected ON COMMIT DROP AS
 SELECT DISTINCT event_id FROM vt90_manual_event_audit
 WHERE action='update' AND actor_id IS NOT NULL
 UNION
 SELECT e.id FROM vt90_manual_events e JOIN vt90_review_drafts d ON d.manual_event_id=e.id
 WHERE e.gravita='GRAVISSIMO' OR e.codice_evento IS DISTINCT FROM d.suggested_code
 OR e.note_opzionali IS DISTINCT FROM concat('SofaScore: ',d.stat_key,'=',d.raw_count,
   ' · episodio ',d.occurrence,'/',d.raw_count,'. ',
   array_to_string(ARRAY(SELECT jsonb_array_elements_text(COALESCE(d.raw_details->'warnings','[]'::jsonb))),' '),
   ' https://www.sofascore.com/api/v1/event/',d.source_event_id,'/lineups');

CREATE TEMP TABLE vt90_policy_before ON COMMIT DROP AS
 SELECT e.* FROM vt90_manual_events e JOIN vt90_review_drafts d ON d.manual_event_id=e.id
 WHERE e.deleted_at IS NULL;

UPDATE vt90_manual_events e SET origine='admin'
 WHERE e.id IN (SELECT event_id FROM vt90_policy_protected);

UPDATE vt90_manual_events e SET deleted_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP,revision=e.revision+1
 FROM vt90_review_drafts d
 WHERE d.manual_event_id=e.id AND e.deleted_at IS NULL
 AND e.id NOT IN (SELECT event_id FROM vt90_policy_protected)
 AND (d.stat_key IN ('bigChanceMissed','errorLeadToAShot','clearanceOffLine')
      OR (d.stat_key='penaltyConceded' AND NOT (
          COALESCE(d.raw_details#>>'{penalty,outcome}','') IN ('goal','not_goal')
          AND (d.raw_details#>>'{penalty,id}' IS NOT NULL OR d.raw_details#>>'{penalty,minute}' IS NOT NULL))));

-- One imported event per type and player/match. A manual correction supersedes it.
WITH ranked AS (
 SELECT e.id,row_number() OVER(PARTITION BY e.id_partita,e.id_giocatore,e.codice_evento ORDER BY e.id) AS number
 FROM vt90_manual_events e JOIN vt90_review_drafts d ON d.manual_event_id=e.id
 WHERE e.deleted_at IS NULL AND e.id NOT IN(SELECT event_id FROM vt90_policy_protected)
 AND d.stat_key IN ('errorLeadToAGoal','penaltyConceded')
)
UPDATE vt90_manual_events e SET deleted_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP,revision=e.revision+1
 FROM ranked r WHERE e.id=r.id AND (r.number>1 OR EXISTS(
   SELECT 1 FROM vt90_manual_events other WHERE other.id<>e.id AND other.deleted_at IS NULL
   AND other.id_partita=e.id_partita AND other.id_giocatore=e.id_giocatore
   AND other.codice_evento=e.codice_evento AND
   (other.id IN(SELECT event_id FROM vt90_policy_protected) OR
    NOT EXISTS(SELECT 1 FROM vt90_review_drafts d WHERE d.manual_event_id=other.id))));

UPDATE vt90_manual_events e SET gravita='AUTO_OPTA',origine='sofascore',
 updated_at=CURRENT_TIMESTAMP,revision=e.revision+1
 FROM vt90_review_drafts d WHERE d.manual_event_id=e.id AND e.deleted_at IS NULL
 AND e.id NOT IN(SELECT event_id FROM vt90_policy_protected)
 AND d.stat_key IN ('errorLeadToAGoal','penaltyConceded');

UPDATE vt90_review_drafts d SET status='withdrawn',
 raw_details=raw_details||'{"policy_reason":"retired_counter_or_duplicate"}'::jsonb,
 revision=d.revision+1,updated_at=CURRENT_TIMESTAMP
 WHERE (d.manual_event_id IN(SELECT id FROM vt90_manual_events WHERE deleted_at IS NOT NULL)
   OR (d.status='pending' AND (d.stat_key IN ('bigChanceMissed','errorLeadToAShot','clearanceOffLine') OR d.occurrence>1
       OR (d.stat_key='penaltyConceded' AND (COALESCE(d.raw_details#>>'{penalty,outcome}','') NOT IN ('goal','not_goal')
           OR (d.raw_details#>>'{penalty,id}' IS NULL AND d.raw_details#>>'{penalty,minute}' IS NULL))))))
 AND d.status IN ('pending','approved');
UPDATE vt90_review_drafts d SET gravita=e.gravita,revision=d.revision+1,updated_at=CURRENT_TIMESTAMP
 FROM vt90_manual_events e WHERE d.manual_event_id=e.id AND e.deleted_at IS NULL AND d.gravita<>e.gravita;

INSERT INTO vt90_manual_event_audit(event_id,actor_id,action,before_data,after_data)
 SELECT e.id,NULL,CASE WHEN e.deleted_at IS NULL THEN 'update' ELSE 'delete' END,to_jsonb(b),to_jsonb(e)
 FROM vt90_policy_before b JOIN vt90_manual_events e ON e.id=b.id
 WHERE to_jsonb(b) IS DISTINCT FROM to_jsonb(e);

ALTER TABLE vt90_manual_events ADD CONSTRAINT vt90_auto_opta_supported
 CHECK(gravita<>'AUTO_OPTA' OR (origine='sofascore' AND codice_evento IN
 ('ERR_PORTIERE_GOL','ERR_MOVIMENTO_GOL','RIGORE_CAUSATO_GOL','RIGORE_CAUSATO_NO_GOL')));
CREATE UNIQUE INDEX vt90_one_active_source_event ON vt90_manual_events(id_partita,id_giocatore,codice_evento)
 WHERE origine='sofascore' AND deleted_at IS NULL;
INSERT INTO derived_data_revisions(table_name) VALUES('vt90_review_fixture_cache') ON CONFLICT DO NOTHING;
CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON vt90_review_fixture_cache
 FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed();
