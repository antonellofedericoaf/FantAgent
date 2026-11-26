-- Query provider team metrics by match and period without discarding original values.
CREATE OR REPLACE VIEW api_football_match_team_metrics AS
 SELECT d.season,d.league_id,d.external_fixture_id,d.external_team_id,d.local_match_id,d.local_team_id,
 p.period,metric->>'type' AS metric_name,metric->>'value' AS original_value,
 CASE WHEN replace(metric->>'value',chr(37),'') ~ '^-?[0-9]+([.][0-9]+)?$'
      THEN replace(metric->>'value',chr(37),'')::NUMERIC ELSE NULL END AS numeric_value,
 CASE WHEN right(metric->>'value',1)=chr(37) THEN 'percent' ELSE 'number' END AS value_kind,
 d.imported_at
 FROM api_football_datasets d
 CROSS JOIN (VALUES('full_time','statistics'),('first_half','statistics_1h'),('second_half','statistics_2h')) AS p(period,field)
 CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(d.payload->p.field)='array' THEN d.payload->p.field ELSE '[]'::jsonb END) AS metric
 WHERE d.kind='fixture_period_statistics'
 OR (d.kind='fixture_team_statistics' AND NOT EXISTS(
   SELECT 1 FROM api_football_datasets n WHERE n.kind='fixture_period_statistics'
    AND n.season=d.season AND n.external_fixture_id=d.external_fixture_id
    AND n.external_team_id=d.external_team_id));
CREATE OR REPLACE VIEW api_football_match_events AS
 SELECT season,league_id,external_fixture_id,external_team_id,external_player_id,
 local_match_id,local_player_id,
 NULLIF(payload#>>'{time,elapsed}','')::INTEGER AS minute,
 NULLIF(payload#>>'{time,extra}','')::INTEGER AS extra_minute,
 payload->>'type' AS event_type,payload->>'detail' AS detail,
 payload#>>'{assist,id}' AS assist_player_id,payload->>'comments' AS comments,payload
 FROM api_football_datasets WHERE kind='fixture_event';
