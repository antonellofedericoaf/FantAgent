"""Read-only participation with dated absence evidence and explicit unknown coverage."""
from datetime import datetime, timezone
from sqlalchemy import text
from app.normalization.team_names import same_team


def day(value):
    try:return datetime.fromisoformat(str(value).replace('Z','+00:00')).date().isoformat()
    except (ValueError,TypeError):
        try:return datetime.strptime(str(value),'%d.%m.%y').date().isoformat()
        except (ValueError,TypeError):return None


def absence_kind(status, reason=''):
    value=(str(status or '')+' '+str(reason or '')).casefold()
    if any(x in value for x in ('suspend','squalific','red card','yellow card','suspension')):return 'suspended'
    if any(x in value for x in ('injur','infortun','illness','malatt','ankle','knee','muscle','surgery','knock','groin','thigh','calf','achilles','fever','virus','fracture','ligament')):return 'injury'
    if any(x in value for x in ('technical','tecnica','bench','panchina','rest','coach')):return 'bench'
    if any(x in value for x in ('not_called','not_in_squad','non convoc')):return 'not_in_squad'
    return 'unknown'


def absence_summary(rows):
    counts={'missed':0,'injury':0,'suspended':0,'bench':0,'not_in_squad':0,'unknown':0}
    for row in rows:
        if row.get('played'):continue
        kind=row.get('attendance_status') or ('bench' if row.get('on_bench') else absence_kind(row.get('absence_status')))
        if kind not in counts:kind='unknown'
        counts[kind]+=1
        if row.get('played') is False:counts['missed']+=1
    return counts


class PlayerParticipationService:
    @staticmethod
    def active_team(team, stamp, transfers):
        events=[]
        for transfer in transfers:
            date=day(transfer.get('date'));clubs=transfer.get('teams') or {}
            if not date:continue
            if same_team((clubs.get('in') or {}).get('name'),team):events.append((date,True))
            if same_team((clubs.get('out') or {}).get('name'),team):events.append((date,False))
        events.sort()
        previous=[event for event in events if event[0]<=stamp]
        if previous:return previous[-1][1]
        return not events or not events[0][1]

    @staticmethod
    def classify(row, datasets, injuries, events, returns):
        if row.get('played'):return None,None
        if row.get('on_bench'):return 'bench','Panchina: non entrato'
        fixture=str(row.get('api_fixture_id'));stamp=day(row.get('kickoff_at') or row.get('date'))
        for data in datasets:
            payload=data.get('payload') or {}
            if data['kind']=='injury' and str((payload.get('fixture') or {}).get('id'))==fixture:
                info=payload.get('player') or {}
                if info.get('type')=='Missing Fixture':
                    reason=info.get('reason') or 'Assenza segnalata dal fornitore'
                    kind=absence_kind('',reason)
                    return ('not_in_squad' if kind=='unknown' else kind),reason
        for event in events:
            start,end=day(event.get('start_date')),day(event.get('end_date'))
            if not start or not stamp or not (start<=stamp and (not end or stamp<=end)):continue
            if event.get('source')=='lega_serie_a' and not (row.get('competition') or '').casefold().startswith('serie a'):continue
            kind=absence_kind(event.get('status'),event.get('reason'))
            if kind!='unknown' and not any(start<d<=stamp for d in returns):return kind,event.get('reason') or event.get('status')
        for injury in injuries:
            start,end=day(injury.get('start_date')),day(injury.get('end_date'))
            if start and stamp and start<=stamp and (not end or stamp<=end) and not any(start<d<=stamp for d in returns):
                return 'injury',injury.get('injury_type') or 'Infortunio segnalato'
        if row.get('lineup_complete'):return 'not_in_squad','Non presente nell’elenco dei convocati'
        return 'unknown','Formazioni o dati di presenza non disponibili'

    def complete(self, connection, season, player, external_id, matches, datasets, injuries):
        if not player or not external_id:return matches
        params={'id':player['id'],'external':int(external_id),'season':season}
        lineup_rows=connection.execute(text('''SELECT l.match_id,l.team_name FROM match_team_lineups l
            JOIN matches m ON m.id=l.match_id WHERE m.football_season=:season AND l.source='api_football'
            AND CAST(l.raw_data AS JSONB) @> jsonb_build_object('players',jsonb_build_array(jsonb_build_object('player',jsonb_build_object('id',CAST(:external AS INTEGER)))))'''),params).mappings().all()
        teams={r['team_name'] for r in lineup_rows}
        for data in datasets:
            if data['kind']=='player_season':
                team=((data.get('payload') or {}).get('statistics') or {}).get('team') or {}
                if team.get('name'):teams.add(team['name'])
        current_year=datetime.now(timezone.utc).year-int(datetime.now(timezone.utc).month<7)
        if season==f'{current_year}-{current_year+1}' and player.get('team'):teams.add(player['team'])
        if not teams:return matches
        params['teams']=[name.casefold() for name in teams]
        calendar=connection.execute(text('''SELECT m.id AS match_id,m.date,m.kickoff_at,m.competition,
            m.home_team,m.away_team,m.home_score,m.away_score,m.is_friendly,x.external_id AS api_fixture_id,
            l.team_name,l.raw_data AS lineup_data,f.payload#>>'{fixture,status,elapsed}' AS duration_minutes
            FROM matches m JOIN match_external_identities x ON x.match_id=m.id AND x.source='api_football'
            LEFT JOIN api_football_datasets f ON f.kind='fixture' AND f.season=m.football_season AND f.external_fixture_id=x.external_id::BIGINT
            LEFT JOIN match_team_lineups l ON l.match_id=m.id AND l.source='api_football' AND LOWER(l.team_name)=ANY(:teams)
            WHERE m.football_season=:season AND m.status='completed' AND m.competition_scope='club'
              AND (LOWER(m.home_team)=ANY(:teams) OR LOWER(m.away_team)=ANY(:teams))
            ORDER BY m.kickoff_at DESC NULLS LAST,m.id DESC'''),params).mappings().all()
        events=[dict(r) for r in connection.execute(text('''SELECT source,status,reason,start_date,end_date
            FROM player_availability_events WHERE player_id=:id ORDER BY collected_at DESC'''),params).mappings()]
        transfers=[t for d in datasets if d['kind']=='transfers' for t in (d.get('payload') or {}).get('transfers',[])]
        returns=[day(r.get('kickoff_at') or r.get('date')) for r in matches if r.get('played')]
        historical=connection.execute(text('''SELECT DISTINCT m.kickoff_at,m.date FROM appearances a
            JOIN matches m ON m.id=a.match_id WHERE a.player_id=:id AND a.source='api_football' AND a.played'''),params).mappings().all()
        returns.extend(day(r.get('kickoff_at') or r.get('date')) for r in historical)
        returns=[d for d in returns if d]
        by_match={r['match_id']:dict(r) for r in matches}
        for game in calendar:
            stamp=day(game.get('kickoff_at') or game.get('date'))
            if not stamp or stamp>datetime.now(timezone.utc).date().isoformat():continue
            relevant=[name for name in teams if (same_team(name,game['home_team']) or same_team(name,game['away_team'])) and self.active_team(name,stamp,transfers)]
            if not relevant:continue
            lineup=game.get('lineup_data') or {};players=lineup.get('players') or []
            complete=sum(not p.get('substitute') for p in players)>=11
            row=by_match.get(game['match_id'],{'source':'api_football','played':None,'starter':False,'on_bench':False,'minutes':None,'rating':None})
            row.update({k:game[k] for k in ('match_id','date','kickoff_at','competition','home_team','away_team','home_score','away_score','api_fixture_id','is_friendly')})
            row['lineup_complete']=complete
            row['player_team']=game.get('team_name') or relevant[0]
            row['duration_minutes']=game.get('duration_minutes')
            if not row.get('played'):
                kind,reason=self.classify(row,datasets,injuries,events,returns)
                row.update(attendance_status=kind,absence_reason=reason)
                if kind!='unknown':row['played']=False
                row['absence_status']={'injury':'Infortunio','suspended':'Squalifica','bench':'Scelta tecnica','not_in_squad':'Non convocato','unknown':'Presenza da verificare'}[kind]
            by_match[row['match_id']]=row
        return sorted(by_match.values(),key=lambda r:str(r.get('kickoff_at') or ''),reverse=True)
