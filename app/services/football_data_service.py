"""Read-only public football views over the local archive; never call a provider."""
from datetime import date
import re

from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.player_identity_service import resolve_player_id

KINDS = {
    'team': 'Squadre e stadi', 'team_season': 'Rendimento squadre',
    'standing': 'Classifica', 'fixture': 'Calendario', 'fixture_detail': 'Tabellini',
    'fixture_event': 'Eventi delle partite', 'fixture_team_statistics': 'Statistiche delle partite',
    'fixture_period_statistics': 'Statistiche per tempo', 'player_profile': 'Profili calciatori',
    'player_season': 'Statistiche stagionali calciatori', 'squad': 'Rose attuali',
    'injury': 'Assenze nelle partite', 'transfers': 'Trasferimenti', 'coach': 'Allenatori',
    'prediction': 'Previsioni del fornitore', 'topscorers': 'Classifica marcatori',
    'topassists': 'Classifica assist', 'topyellowcards': 'Classifica ammonizioni',
    'topredcards': 'Classifica espulsioni', 'sidelined': 'Periodi di indisponibilita',
    'trophies': 'Trofei', 'player_teams': 'Carriera nelle squadre',
    'player_seasons': 'Stagioni disponibili', 'league': 'Competizione e copertura',
}


def season_year(value):
    if not re.fullmatch(r'20\d{2}-20\d{2}', value or ''):
        raise ValueError('Stagione non valida.')
    year = int(value[:4])
    if int(value[5:]) != year + 1:
        raise ValueError('Stagione non valida.')
    return year


def safe_photo(value):
    return value if isinstance(value, str) and re.fullmatch(
        r'https://media\.api-sports\.io/football/players/[0-9]+\.png', value
    ) else None


def profile_identity(profile, fallback_name):
    born = (profile.get('birth') or {}).get('date')
    age = None
    try:
        birthday = date.fromisoformat(born)
        today = date.today()
        age = today.year - birthday.year - ((today.month, today.day) < (birthday.month, birthday.day))
        if age < 0 or age > 100:
            age = None
    except (ValueError, TypeError):
        pass
    full_name = ' '.join(str(profile.get(k) or '').strip() for k in ('firstname', 'lastname')).strip()
    return {**profile, 'name': full_name or fallback_name or profile.get('name'),
            'photo': safe_photo(profile.get('photo')), 'age': age}


class FootballDataService:
    def __init__(self, engine=None):
        self.engine = engine or default_engine

    def catalog(self, season):
        season_year(season)
        with self.engine.connect() as c:
            rows = c.execute(text('''SELECT kind,COUNT(*) AS records,MAX(imported_at) AS updated_at
                FROM api_football_datasets WHERE season=:season GROUP BY kind ORDER BY kind'''), {'season': season}).mappings().all()
            seasons = c.execute(text('SELECT DISTINCT season FROM api_football_datasets ORDER BY season DESC')).scalars().all()
            teams = c.execute(text('''SELECT external_team_id AS id,MAX(payload->'team'->>'name') AS name
                FROM api_football_datasets WHERE kind='team' AND season=:season
                GROUP BY external_team_id ORDER BY name'''), {'season': season}).mappings().all()
        return {'season': season, 'seasons': list(seasons),
                'kinds': [{**dict(r), 'label': KINDS.get(r['kind'], r['kind'])} for r in rows],
                'teams': [dict(r) for r in teams]}

    def browse(self, season, kind, team_id=None, player_id=None, query='', page=1, page_size=30):
        season_year(season)
        if kind not in KINDS or page < 1 or page_size not in (30, 40):
            raise ValueError('Filtri o paginazione non validi.')
        if len(query) > 100:
            raise ValueError('Ricerca troppo lunga.')
        conditions = ['d.season=:season', 'd.kind=:kind']
        params = {'season': season, 'kind': kind, 'limit': page_size}
        if team_id is not None:
            conditions.append("(d.external_team_id=:team OR d.payload->'teams'->'home'->>'id'=:team_text OR d.payload->'teams'->'away'->>'id'=:team_text OR                 (d.external_team_id IS NULL AND d.external_player_id IS NOT NULL AND EXISTS(                   SELECT 1 FROM api_football_datasets membership WHERE membership.league_id=d.league_id                   AND membership.season=d.season AND membership.kind='player_season'                   AND membership.external_player_id=d.external_player_id AND membership.external_team_id=:team)))")
            params.update(team=team_id, team_text=str(team_id))
        if query.strip():
            conditions.append("(COALESCE(p.name,'') ILIKE :query ESCAPE '!' OR d.payload::text ILIKE :query ESCAPE '!')")
            params['query'] = '%' + query.strip().replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%'
        with self.engine.connect() as c:
            if player_id is not None:
                conditions.append('d.local_player_id=:player')
                params['player'] = resolve_player_id(c, player_id)
            base = ' FROM api_football_datasets d LEFT JOIN players p ON p.id=d.local_player_id LEFT JOIN matches m ON m.id=d.local_match_id LEFT JOIN api_football_responses r ON r.request_key=d.request_key WHERE ' + ' AND '.join(conditions)
            total = c.execute(text('SELECT COUNT(*)' + base), params).scalar_one()
            pages = max(1, (total + page_size - 1) // page_size)
            page = min(page, pages)
            params['offset'] = (page - 1) * page_size
            rows = c.execute(text('''SELECT d.id,d.kind,d.payload,d.temporal_scope,COALESCE(r.fetched_at,d.imported_at) AS updated_at,
                d.local_player_id AS player_id,d.external_player_id AS api_player_id,p.name AS player_name,
                d.external_fixture_id AS fixture_id,d.external_team_id AS team_id,
                m.date AS match_date,m.home_team,m.away_team''' + base +
                ' ORDER BY d.external_id,d.id LIMIT :limit OFFSET :offset'), params).mappings().all()
        from app.services.vt90_service import Vt90Service
        output=[dict(r) for r in rows]
        if kind=='player_season':
            vt90=Vt90Service(self.engine);lookup=vt90.load(season)
            for row in output:
                stats=row['payload'].get('statistics') or {}
                row.update(vt90.season_averages(lookup,row.get('player_id'),(stats.get('league') or {}).get('id'),row.get('team_id')))
        return {'rows': output, 'total': total, 'page': page,
                'pages': pages, 'page_size': page_size, 'kind': kind, 'season': season}
