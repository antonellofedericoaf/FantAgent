"""Read-only views of imported football data; never call the provider."""
from collections import defaultdict
import math
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.football_data_service import season_year

FINISHED = {'FT', 'AET', 'PEN'}


def numeric(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else None
    except (ValueError, TypeError):
        return None


def percentage(part, total):
    part, total = numeric(part), numeric(total)
    return round(100 * part / total, 1) if part is not None and total and part <= total else None


def player_statistics(stats, row=None):
    """Presentation using the configured completed-pass convention."""
    from app.services.player_performance_metrics import fixture_indicators
    result = fixture_indicators({'api_football': stats})
    def val(group, key):
        return numeric((stats.get(group) or {}).get(key))
    row = row or {}
    result.update({
        'minutes': numeric(row.get('minutes', (stats.get('games') or {}).get('minutes'))),
        'rating': numeric(row.get('rating', (stats.get('games') or {}).get('rating'))),
        'shots': val('shots', 'total'), 'shots_on_target': val('shots', 'on'),
        'shots_on_target_percentage': percentage(val('shots', 'on'), val('shots', 'total')),
        'tackles': val('tackles', 'total'), 'interceptions': val('tackles', 'interceptions'),
        'blocks': val('tackles', 'blocks'), 'clearances': numeric(stats.get('clearances')),
        'dribbled_past': val('dribbles', 'past'), 'saves': val('goals', 'saves'),
        'goals_conceded': val('goals', 'conceded'), 'offsides': numeric(stats.get('offsides')),
        'passes_completed': numeric(row.get('passes_completed')),
        'pass_accuracy_raw': (stats.get('passes') or {}).get('accuracy'),
        'goals': val('goals', 'total'), 'assists': val('goals', 'assists'),
        'yellow_cards': val('cards', 'yellow'), 'red_cards': val('cards', 'red'),
        'yellow_red_cards': val('cards', 'yellowred'),
        'penalties_scored': val('penalty', 'scored'), 'penalties_saved': val('penalty', 'saved'),
        'penalties_missed': val('penalty', 'missed'), 'penalties_won': val('penalty', 'won'),
        'penalties_committed': val('penalty', 'commited'),
        'appearances': val('games', 'appearences'), 'starts': val('games', 'lineups'),
        'substitutions_in': val('substitutes', 'in'), 'substitutions_out': val('substitutes', 'out'),
        'bench': val('substitutes', 'bench'),
    })
    from app.services.player_performance_metrics import pass_counts
    result.update(pass_counts(stats))
    return result


def quotation_changes(rows):
    fields = ('classic_current', 'mantra_current', 'classic_fvm', 'mantra_fvm')
    result, previous = [], None
    for row in rows:
        current = tuple(row.get(k) for k in fields)
        if current == previous:
            continue
        item = dict(row)
        item['initial'] = previous is None
        item['classic_delta'] = (current[0] - previous[0]) if previous is not None and current[0] is not None and previous[0] is not None else None
        result.append(item)
        previous = current
    return result


def rank_players(rows, field):
    return sorted([r for r in rows if r.get(field) is not None and r[field] > 0],
                  key=lambda r: (-r[field], r['name'].casefold()))


def season_players(rows):
    """One row per player, summing different club spells within this league only."""
    grouped = {}
    for row in rows:
        payload = row['payload']; stats = payload.get('statistics') or {}
        if (stats.get('league') or {}).get('id', 135) != 135:
            continue
        player = payload.get('player') or {}; pid = row['external_player_id'] or player.get('id')
        if pid is None:
            continue
        item = grouped.setdefault(pid, {'api_player_id': pid, 'id': row.get('local_player_id'),
            'name': player.get('name') or 'Calciatore', 'teams': [], 'goals': None,
            'assists': None, 'yellow': None, 'red': None, 'minutes': None, 'appearances': None, '_missing': set()})
        team = (stats.get('team') or {}).get('name')
        if team and team not in item['teams']:
            item['teams'].append(team)
        for field, group, key in [('goals','goals','total'),('assists','goals','assists'),
                ('yellow','cards','yellow'),('red_direct','cards','red'),('yellow_red','cards','yellowred'),('minutes','games','minutes'),('appearances','games','appearences')]:
            value = numeric((stats.get(group) or {}).get(key))
            if value is not None:
                item[field] = (item.get(field) or 0) + value
            else:
                item['_missing'].add(field)
    for item in grouped.values():
        for field in item.pop('_missing'):
            item[field] = None
        direct, double = item.get('red_direct'), item.get('yellow_red')
        item['red'] = direct + double if direct is not None and double is not None else None
        item['contributions'] = item['goals'] + item['assists'] if item['goals'] is not None and item['assists'] is not None else None
    return list(grouped.values())


class FootballDisplayService:
    def __init__(self, engine=None):
        self.engine = engine or default_engine

    @staticmethod
    def _rows(c, season, kinds, team_id=None):
        query = '''SELECT d.kind,d.payload,d.external_team_id,d.external_player_id,d.external_fixture_id,
            d.local_team_id,d.local_player_id,d.local_match_id,d.league_id,d.temporal_scope,
            COALESCE(r.fetched_at,d.imported_at) AS updated_at FROM api_football_datasets d
            LEFT JOIN api_football_responses r ON r.request_key=d.request_key
            WHERE d.season=:season AND d.kind=ANY(:kinds)'''
        params = {'season': season, 'kinds': list(kinds)}
        if team_id is not None:
            query += ''' AND (d.external_team_id=:team OR
                (d.kind IN ('fixture','fixture_detail') AND
                 (d.payload#>>'{teams,home,id}'=:team_text OR d.payload#>>'{teams,away,id}'=:team_text)))'''
            params.update(team=team_id, team_text=str(team_id))
        query += ' ORDER BY d.imported_at DESC,d.id DESC'
        return [dict(r) for r in c.execute(text(query), params).mappings()]

    def catalog(self, season):
        season_year(season)
        with self.engine.connect() as c:
            rows = self._rows(c, season, ['team','squad','injury','fixture'])
        teams = []
        for row in rows:
            if row['kind'] != 'team' or row['league_id'] != 135:
                continue
            tid = row['external_team_id']; related = [r for r in rows if r['external_team_id'] == tid]
            squad = next((r for r in related if r['kind'] == 'squad'), None)
            matches = [r for r in rows if r['kind'] == 'fixture' and
                tid in [(r['payload'].get('teams', {}).get(s) or {}).get('id') for s in ('home','away')]]
            injuries = [r for r in related if r['kind'] == 'injury']
            latest_date = max((r['payload'].get('fixture', {}).get('date', '')[:10] for r in matches
                if r['payload'].get('fixture', {}).get('status', {}).get('short') in FINISHED), default=None)
            latest_injuries = {r['external_player_id'] for r in injuries if latest_date and
                str(r['payload'].get('fixture', {}).get('date', ''))[:10] == latest_date}
            teams.append({**row['payload']['team'], 'api_team_id': tid,
                'local_id': row['local_team_id'], 'venue': row['payload'].get('venue'),
                'players': len((squad or {}).get('payload', {}).get('players', [])),
                'matches': sum(r['payload'].get('fixture', {}).get('status', {}).get('short') in FINISHED for r in matches),
                'active_injuries': len(latest_injuries), 'injury_reference': latest_date, 'updated_at': row['updated_at']})
        return {'season': season, 'teams': sorted(teams, key=lambda t: t['name'])}

    def team(self, season, team_id):
        season_year(season)
        with self.engine.connect() as c:
            rows = self._rows(c, season, ['team','team_season','standing','squad','injury',
                'coach','fixture','fixture_team_statistics','fixture_period_statistics','player_season'], team_id)
            team = next((r for r in rows if r['kind'] == 'team' and r['league_id'] == 135), None)
            if not team:
                raise ValueError('Squadra non presente nella stagione selezionata.')
            identities = {int(r.external_id): r.player_id for r in c.execute(text(
                "SELECT external_id,player_id FROM player_external_identities WHERE source='api_football' AND external_id ~ '^[0-9]+$'"))}
        grouped = defaultdict(list)
        for row in rows:
            grouped[row['kind']].append(row)
        def latest(kind):
            return next((r for r in grouped[kind] if r['league_id'] == 135), None)
        squad = latest('squad')
        roster = []
        for player in (squad or {}).get('payload', {}).get('players', []):
            pid = player.get('id')
            stats = [r['payload']['statistics'] for r in grouped['player_season'] if r['external_player_id'] == pid and r['league_id'] == 135]
            roster.append({**player, 'api_player_id': pid, 'local_player_id': identities.get(pid), 'season_statistics': stats})
        from app.services.vt90_service import Vt90Service
        vt90=Vt90Service(self.engine);lookup=vt90.load(season)
        for member in roster:
            member.update(vt90.season_averages(lookup,member.get('local_player_id'),135,team_id))
        stats_index = {(r['external_fixture_id'], r['kind']): r for r in rows if r['kind'].startswith('fixture_')}
        matches = []
        for row in grouped['fixture']:
            p = row['payload']; fid = row['external_fixture_id']
            own = next((s for s in ['home','away'] if p.get('teams', {}).get(s, {}).get('id') == team_id), None)
            if own is None:
                continue
            full = stats_index.get((fid, 'fixture_team_statistics'), {})
            periods = stats_index.get((fid, 'fixture_period_statistics'), {})
            matches.append({**p, 'local_match_id': row['local_match_id'], 'statistics': full.get('payload', {}).get('statistics') or periods.get('payload', {}).get('statistics', []),
                'statistics_1h': periods.get('payload', {}).get('statistics_1h', []),
                'statistics_2h': periods.get('payload', {}).get('statistics_2h', []), 'own_side': own})
        matches.sort(key=lambda r: r.get('fixture', {}).get('date') or '', reverse=True)
        injuries, seen = [], set()
        for row in grouped['injury']:
            p = row['payload']; key = (row['external_player_id'], row['external_fixture_id'], str(p.get('player', {}).get('reason')))
            if key in seen:
                continue
            seen.add(key)
            injuries.append({**p, 'local_player_id': identities.get(row['external_player_id']), 'api_player_id': row['external_player_id'], 'updated_at': row['updated_at']})
        from app.services.injury_return_service import report_returns
        with self.engine.connect() as c:
            report_returns(c, injuries)
        injuries.sort(key=lambda r: r.get('fixture', {}).get('date') or '', reverse=True)
        return {'season': season, 'api_team_id': team_id, **team['payload'], 'updated_at': team['updated_at'],
            'statistics': (latest('team_season') or {}).get('payload'),
            'standing': (latest('standing') or {}).get('payload'), 'roster': roster,
            'roster_updated_at': squad['updated_at'] if squad else None,
            'roster_scope': squad['temporal_scope'] if squad else None,
            'coaches': [r['payload'] for r in grouped['coach']], 'matches': matches,
            'injuries': injuries, 'statistics_updated_at': (latest('team_season') or {}).get('updated_at')}

    def season(self, season):
        season_year(season)
        with self.engine.connect() as c:
            rows = [r for r in self._rows(c, season, ['standing','player_season']) if r['league_id'] == 135]
        players = season_players([r for r in rows if r['kind'] == 'player_season'])
        standings = sorted([r['payload'] for r in rows if r['kind'] == 'standing'], key=lambda p: p.get('rank') or 999)
        return {'season': season, 'standings': standings,
            'standings_updated_at': max((r['updated_at'] for r in rows if r['kind'] == 'standing'), default=None),
            'statistics_updated_at': max((r['updated_at'] for r in rows if r['kind'] == 'player_season'), default=None),
            'player_count': len(players), 'leaderboards': {field: rank_players(players, field) for field in
                ['goals','assists','contributions','yellow','red','minutes']}}

    @staticmethod
    def jersey(c, season, external_id):
        if not external_id:
            return None
        squad = c.execute(text('''SELECT d.payload,COALESCE(r.fetched_at,d.imported_at) AS updated_at
            FROM api_football_datasets d LEFT JOIN api_football_responses r ON r.request_key=d.request_key
            WHERE season=:season AND kind='squad' AND EXISTS(SELECT 1 FROM jsonb_array_elements(d.payload->'players') p
              WHERE p->>'id'=:player) ORDER BY d.imported_at DESC,d.id DESC LIMIT 1'''),
            {'season': season, 'player': str(external_id)}).mappings().first()
        if not squad:
            return None
        team = squad['payload']['team']; player = next(p for p in squad['payload']['players'] if str(p.get('id')) == str(external_id))
        detail = c.execute(text('''SELECT l.kit FROM api_football_datasets d
            CROSS JOIN LATERAL jsonb_array_elements(d.payload->'lineups') l(kit)
            WHERE season=:season AND kind='fixture_detail' AND l.kit#>>'{team,id}'=:team
            ORDER BY d.payload#>>'{fixture,date}' DESC,d.imported_at DESC LIMIT 1'''),
            {'season': season, 'team': str(team['id'])}).scalar() or {}
        colors = (detail.get('team', {}).get('colors') or {}).get('goalkeeper' if player.get('position') == 'Goalkeeper' else 'player') or {}
        return {'team': team, 'number': player.get('number'), 'name': player.get('name'),
                'colors': colors, 'updated_at': squad['updated_at']}
