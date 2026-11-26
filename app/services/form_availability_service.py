"""Dated football availability evidence. A profile boolean never clears an episode."""
from datetime import datetime, timezone, timedelta
from sqlalchemy import text
from app.database.connection import engine


class FormAvailabilityService:
    RECENT_REPORT_DAYS = 21

    def load(self, player_ids, as_of=None):
        if not player_ids:
            return {}
        now = as_of or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        today = now.date().isoformat()
        with engine.connect() as c:
            episodes = c.execute(text('''SELECT player_id,source,start_date,end_date,injury_type AS reason,collected_at
                FROM player_injuries WHERE player_id=ANY(:ids) AND start_date<=:day
                AND (end_date IS NULL OR end_date>=:day) AND collected_at<=:now'''), {'ids': player_ids, 'day': today, 'now': now}).mappings().all()
            events = c.execute(text('''SELECT player_id,source,status,reason,start_date,end_date,collected_at
                FROM player_availability_events WHERE player_id=ANY(:ids) AND start_date<=:day
                AND (end_date IS NULL OR end_date>=:day) AND collected_at<=:now'''), {'ids': player_ids, 'day': today, 'now': now}).mappings().all()
            reports = c.execute(text('''SELECT d.local_player_id AS player_id,d.kind,d.payload,
                COALESCE(r.fetched_at,d.imported_at) AS checked_at FROM api_football_datasets d
                LEFT JOIN api_football_responses r ON r.request_key=d.request_key
                WHERE d.local_player_id=ANY(:ids) AND d.kind IN ('injury','player_profile','sidelined')
                AND COALESCE(r.fetched_at,d.imported_at)<=:now'''), {'ids': player_ids, 'now': now}).mappings().all()
            latest = dict(c.execute(text('''SELECT a.player_id,MAX(m.kickoff_at) FROM appearances a
                JOIN matches m ON m.id=a.match_id WHERE a.player_id=ANY(:ids)
                AND a.source='api_football' AND a.played AND m.kickoff_at IS NOT NULL AND m.kickoff_at::timestamptz<=:now
                GROUP BY a.player_id'''), {'ids': player_ids, 'now': now}).all())
        return self.resolve(player_ids, episodes, events, reports, latest, now)

    @staticmethod
    def stamp(value):
        try:
            result = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace('Z', '+00:00'))
            return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result
        except (ValueError, TypeError):
            return None

    @classmethod
    def resolve(cls, ids, episodes, events, reports, latest, now):
        result = {}
        for pid in ids:
            evidence = []
            last_played = cls.stamp(latest.get(pid))
            for e in episodes:
                if e['player_id'] != pid:
                    continue
                start = cls.stamp(e['start_date'])
                if last_played and start and last_played > start:
                    continue
                evidence.append({'status': 'unavailable', 'source': e['source'], 'reason': e['reason'],
                                 'date': e['start_date'], 'checked_at': str(e['collected_at']), 'kind': 'open_episode', 'end_date':e.get('end_date')})
            profile = None
            for row in reports:
                if row['player_id'] != pid:
                    continue
                p = row['payload'] or {}
                if row['kind'] == 'player_profile':
                    if profile is None or row['checked_at'] > profile['checked_at']:
                        profile = row
                    continue
                if row['kind'] == 'injury':
                    when = cls.stamp((p.get('fixture') or {}).get('date'))
                    if not when or abs((when - now).total_seconds()) > cls.RECENT_REPORT_DAYS * 86400:
                        continue
                    if last_played and last_played > when:
                        continue
                    item = p.get('player') or {}
                    evidence.append({'status': 'review' if item.get('type') == 'Questionable' else 'unavailable',
                        'source': 'api_football', 'reason': item.get('reason'), 'date': when.date().isoformat(),
                        'checked_at': str(row['checked_at']), 'kind': 'fixture_report', 'fixture_id': (p.get('fixture') or {}).get('id')})
                if row['kind'] == 'sidelined':
                    start, end = cls.stamp(p.get('start')), cls.stamp(p.get('end'))
                    if start and start <= now and (not end or end >= now) and not (last_played and last_played > start):
                        evidence.append({'status': 'unavailable', 'source': 'api_football', 'reason': p.get('type'),
                            'date': p['start'], 'checked_at': str(row['checked_at']), 'kind': 'open_episode', 'end_date':p.get('end')})
            explicit = sorted([e for e in events if e['player_id'] == pid], key=lambda e: str(e['start_date']), reverse=True)
            active = [e for e in evidence if e['status'] == 'unavailable']
            corroborated = any(e['kind'] == 'fixture_report' for e in active)
            recent = any((cls.stamp(e.get('checked_at')) or now - timedelta(days=999)) >= now - timedelta(days=cls.RECENT_REPORT_DAYS) for e in active)
            state = 'unavailable' if active and (corroborated or recent) else 'review' if evidence else 'no_reported_absence'
            reason = active[0]['reason'] if active else evidence[0]['reason'] if evidence else 'Nessuna assenza segnalata nei dati disponibili'
            if explicit:
                e = explicit[0]
                if e['source'] == 'manual' or not evidence or e['start_date'] >= max(x['date'] for x in evidence):
                    state = 'available' if e['status'] in {'active', 'available'} else 'review' if e['status'] in {'doubtful', 'unknown'} else 'unavailable'
                    reason = e['reason'] or e['status']
                    evidence.append({'status': state, 'source': e['source'], 'date': e['start_date'], 'reason': reason, 'kind': 'explicit_event','end_date':e.get('end_date')})
            flag = (profile['payload'] or {}).get('injured') if profile else None
            if flag is True and state == 'no_reported_absence':
                state, reason = 'review', 'Profilo del fornitore segnala un problema; verificare la prossima gara'
            deadlines = [(cls.stamp(e.get('date')) or now) + timedelta(days=cls.RECENT_REPORT_DAYS) for e in evidence]
            deadlines.extend(cls.stamp(e['end_date']) + timedelta(days=1) for e in explicit if cls.stamp(e.get('end_date')))
            future = [d for d in deadlines if d > now]
            result[pid] = {'availability_valid_until': min(future).isoformat() if future else None,'availability_status': state, 'availability_reason': reason,
                'availability_return_date': max((str(e['end_date']) for e in evidence if e.get('end_date')),default=None), 'availability_checked_at': now.isoformat(), 'availability_evidence': evidence,
                'availability_conflict': flag is False and state == 'unavailable'}
        return result
