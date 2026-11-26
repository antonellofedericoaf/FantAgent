"""Enrich IFF inputs from local per-match API data and fixture events only."""
from collections import defaultdict
from sqlalchemy import text
from app.database.connection import engine as default_engine


def count(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
        return int(parsed) if parsed >= 0 and parsed.is_integer() else None
    except (TypeError, ValueError):
        return None


def value(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        from math import isfinite
        parsed = float(value)
        return parsed if isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


class FantasyFixtureService:
    def __init__(self, engine=None):
        self.engine = engine or default_engine

    def load(self, season):
        with self.engine.connect() as c:
            aliases = dict(c.execute(text('SELECT source_player_id,target_player_id FROM player_merges')).all())
            identities = {str(ext): pid for ext,pid in c.execute(text("SELECT external_id,player_id FROM player_external_identities WHERE source='api_football'"))}
            fixtures = {mid: str(ext) for mid,ext in c.execute(text("SELECT match_id,external_id FROM match_external_identities WHERE source='api_football'"))}
            stats = [dict(r) for r in c.execute(text("""SELECT a.player_id,a.match_id,s.raw_stats,
                to_jsonb(ps)-ARRAY['id','appearance_id'] AS extra
                FROM appearances a JOIN matches m ON m.id=a.match_id
                LEFT JOIN appearance_advanced_stats s ON s.appearance_id=a.id AND s.source=a.source
                LEFT JOIN player_stats ps ON ps.appearance_id=a.id
                WHERE a.source='api_football' AND m.football_season=:season"""), {'season':season}).mappings()]
            datasets = [dict(r) for r in c.execute(text("""SELECT kind,external_fixture_id,payload FROM api_football_datasets
                WHERE season=:season AND kind IN ('fixture_event','fixture_detail')"""), {'season':season}).mappings()]
            responses = c.execute(text("""SELECT parameters->>'fixture' FROM api_football_responses
                WHERE endpoint IN ('fixtures/events','/fixtures/events') AND status IN ('complete','empty')""")).scalars().all()
        def canonical(pid):
            seen = set()
            while pid in aliases and pid not in seen:
                seen.add(pid); pid = aliases[pid]
            return pid
        identities = {ext:canonical(pid) for ext,pid in identities.items()}
        events = defaultdict(list); covered = {str(fid) for fid in responses if fid is not None}
        for row in datasets:
            fid = str(row['external_fixture_id'])
            if row['kind']=='fixture_detail' and isinstance(row['payload'].get('events'),list):
                covered.add(fid)
                # The event dataset and detail often contain the same events.
                if not events[fid]:events[fid]=list(row['payload']['events'])
        explicit_events = defaultdict(list)
        for row in datasets:
            if row['kind']=='fixture_event':explicit_events[str(row['external_fixture_id'])].append(row['payload'])
        events.update(explicit_events)
        counters = defaultdict(lambda:defaultdict(int))
        for fid,items in events.items():
            seen = set()
            for event in items:
                import json
                key = json.dumps([event.get('type'),event.get('detail'),event.get('team'),event.get('player'),event.get('assist'),event.get('time')],sort_keys=True,ensure_ascii=False)
                if key in seen:continue
                seen.add(key)
                pid = identities.get(str((event.get('player') or {}).get('id')))
                if pid is None:continue
                target = counters[(fid,pid)]
                kind = str(event.get('type') or '').casefold()
                detail = str(event.get('detail') or '').casefold()
                if kind=='goal':
                    if detail=='own goal':target['own_goals']+=1
                    elif detail=='missed penalty':target['penalties_missed']+=1
                    else:
                        target['goals']+=1
                        if detail=='penalty':target['penalty_goals']+=1
                        assist = identities.get(str((event.get('assist') or {}).get('id')))
                        if assist is not None:counters[(fid,assist)]['assists']+=1
                if kind=='card':
                    if 'red' in detail or 'second yellow' in detail:target['red_cards']+=1
                    elif 'yellow' in detail:target['yellow_cards']+=1
        output = {}
        for row in stats:
            pid = canonical(row['player_id']);fid = fixtures.get(row['match_id'])
            raw = row['raw_stats'] or {};api = raw.get('api_football') or {};extra = row['extra'] or {}
            event_counts = counters[(fid,pid)]
            fields = {'goals':(api.get('goals') or {}).get('total'),
                'penalty_goals':(api.get('penalty') or {}).get('scored'),
                'assists':(api.get('goals') or {}).get('assists'),
                'penalties_saved':(api.get('penalty') or {}).get('saved'),
                'penalties_missed':(api.get('penalty') or {}).get('missed'),
                'yellow_cards':(api.get('cards') or {}).get('yellow'),
                'red_cards':(api.get('cards') or {}).get('red'),
                'own_goals':extra.get('own_goals',raw.get('ownGoals')),
                'goals_conceded':(api.get('goals') or {}).get('conceded')}
            resolved = {};missing = []
            event_fields = {'goals','penalty_goals','assists','penalties_missed','yellow_cards','red_cards','own_goals'}
            for field,item in fields.items():
                observed = count(item)
                if field in event_fields and (fid in covered or field in event_counts):
                    observed = max(observed or 0,event_counts.get(field,0))
                if observed is None:missing.append(field)
                else:resolved[field]=observed
            # A supplied per-match fantasy vote overrides all recalculation.
            supplied = next((value(source.get(key)) for source in (raw,api,extra)
                for key in ('fantavoto','fantasy_rating','fantasy_vote') if value(source.get(key)) is not None),None)
            resolved.update(fantavoto=supplied,missing=missing,events_complete=fid in covered,
                is_goalkeeper=str((api.get('games') or {}).get('position') or '').casefold() in {'g','p','goalkeeper','portiere'})
            key=(pid,row['match_id'])
            if key not in output or len(missing)<len(output[key]['missing']):output[key]=resolved
        return output
