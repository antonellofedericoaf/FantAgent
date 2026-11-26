"""Associate a recorded episode end only with the same player's dated injury report."""
from datetime import date
from sqlalchemy import text


def report_returns(connection,reports):
    ids=list({r.get('api_player_id') or r.get('external_player_id') or (r.get('player') or {}).get('id') for r in reports}-{None})
    if not ids:return reports
    periods=[dict(r) for r in connection.execute(text("""SELECT external_player_id AS pid,payload->>'start' AS start,payload->>'end' AS finish,'API-Football' AS source
      FROM api_football_datasets WHERE kind='sidelined' AND external_player_id=ANY(:ids)
      UNION ALL SELECT x.external_id::int,i.start_date,i.end_date,i.source FROM player_injuries i
      JOIN player_external_identities x ON x.player_id=i.player_id AND x.source='api_football'
      WHERE x.external_id ~ '^[0-9]+$' AND x.external_id::int=ANY(:ids)"""),{'ids':ids}).mappings()]
    def day(value):
        try:return date.fromisoformat(str(value)[:10])
        except (TypeError,ValueError):return None
    for report in reports:
        pid=report.get('api_player_id') or report.get('external_player_id') or (report.get('player') or {}).get('id')
        when=day((report.get('fixture') or {}).get('date'))
        candidates=[p for p in periods if p['pid']==pid and when and day(p['start']) and day(p['finish']) and day(p['start'])<=when<=day(p['finish'])]
        chosen=max(candidates,key=lambda p:(p['start'],p['finish'])) if candidates else None
        report['return_date']=chosen['finish'] if chosen else None
        report['return_source']=chosen['source'] if chosen else None
    return reports
