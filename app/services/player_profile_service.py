"""One canonical player profile with provider statistics kept distinguishable."""
import re
from sqlalchemy import text

from app.database.connection import engine as default_engine
from app.services.football_data_service import profile_identity, season_year
from app.services.player_identity_service import resolve_player_id
from app.services.player_participation_service import PlayerParticipationService, absence_summary
from app.services.player_match_bonus_service import match_bonus_counts
from app.services.football_display_service import FootballDisplayService, player_statistics, quotation_changes


def normalize_competition(value):
    name=re.sub(r'\s*\([^)]*\)\s*$', '', value or '').strip()
    lower=name.casefold()
    if 'friendl' in lower or 'amichevol' in lower:return 'Amichevoli'
    if 'conference league' in lower:return 'Conference League'
    if 'europa league' in lower:return 'Europa League'
    if 'champions league' in lower:return 'Champions League'
    return name or None


def choose_matches(rows, api_calendar=False):
    """Keep the authoritative calendar separate from unmatched legacy fixtures."""
    rows = [{**r, 'competition': normalize_competition(r.get('competition'))} for r in rows]
    api = [r for r in rows if r['source'] == 'api_football']
    canonical = list(api)
    legacy = []
    keys = {(r['match_id'], r['competition']) for r in api}
    for row in rows:
        if row['source'] == 'api_football':
            continue
        if api_calendar or (row['match_id'], row['competition']) in keys or (api and (row['competition'] or '').casefold().startswith('serie a')):
            legacy.append(row)
        else:
            key = (row['match_id'], row['competition'])
            if key not in keys:
                canonical.append(row)
                keys.add(key)
    return sorted(canonical, key=lambda r: str(r.get('kickoff_at') or ''), reverse=True), legacy


def summarize(rows):
    played = [r for r in rows if r.get('played')]
    def known_sum(field):
        values = [r[field] for r in played if r.get(field) is not None]
        return sum(values) if values else None
    from app.services.vt90_service import Vt90Service
    vt90_summary=Vt90Service.averages(played)
    ratings = [float(r['rating']) for r in played if r.get('rating') is not None]
    return {**vt90_summary, 'absence_summary': absence_summary(rows), 'appearances': len(played), 'starts': sum(bool(r.get('starter')) for r in played),
            'minutes': known_sum('minutes'), 'goals': known_sum('goals'),
            'assists': known_sum('assists'), 'rating': round(sum(ratings) / len(ratings), 2) if ratings else None,
            'rating_samples': len(ratings), 'minutes_samples': sum(r.get('minutes') is not None for r in played)}


class PlayerProfileService:
    def __init__(self, engine=None):
        self.engine = engine or default_engine

    def get(self, season, player_id=None, external_id=None):
        season_year(season)
        with self.engine.connect() as c:
            if player_id is not None:
                player_id = resolve_player_id(c, player_id)
            elif external_id is not None:
                player_id = c.execute(text("SELECT player_id FROM player_external_identities WHERE source='api_football' AND external_id=:id"), {'id': str(external_id)}).scalar()
            player = c.execute(text('SELECT p.id,p.name,p.position,p.role,p.status,t.name AS team FROM players p LEFT JOIN teams t ON t.id=p.team_id WHERE p.id=:id'), {'id': player_id}).mappings().first() if player_id else None
            original_player_name = player['name'] if player else None
            if player:
                external_id = c.execute(text("SELECT external_id FROM player_external_identities WHERE player_id=:id AND source='api_football'"), {'id': player_id}).scalar()
            params = {'id': player_id, 'external': int(external_id) if external_id else None, 'season': season}
            profile = c.execute(text("""SELECT payload FROM api_football_datasets WHERE kind='player_profile'
                AND external_player_id=:external ORDER BY imported_at DESC,id DESC LIMIT 1"""), params).scalar() or {}
            if player:
                from app.services.player_name_service import PlayerNameService
                player = {**dict(player), "name":PlayerNameService.choose(player["name"],profile,external_id)}
            datasets = c.execute(text('''SELECT d.kind,d.payload,d.temporal_scope,d.league_id,d.external_team_id,COALESCE(r.fetched_at,d.imported_at) AS updated_at,external_fixture_id AS fixture_id
                FROM api_football_datasets d LEFT JOIN api_football_responses r ON r.request_key=d.request_key WHERE (local_player_id=:id OR external_player_id=:external)
                AND season=:season ORDER BY kind,external_id'''), params).mappings().all()
            if not player and not profile and not datasets:
                raise ValueError('Calciatore non trovato.')
            seasons = c.execute(text('''SELECT DISTINCT football_season AS season FROM matches m JOIN appearances a ON a.match_id=m.id
                WHERE a.player_id=:id AND football_season IS NOT NULL
                UNION SELECT DISTINCT season FROM api_football_datasets
                WHERE local_player_id=:id OR external_player_id=:external ORDER BY season DESC'''), params).scalars().all()
            games = c.execute(text('''SELECT a.match_id,a.source,a.played,a.starter,a.minutes,a.goals,a.assists,a.rating,
                a.yellow_cards,a.red_cards,a.on_bench,a.absence_status,a.substituted_in_minute,a.substituted_out_minute,
                m.date,m.kickoff_at,m.competition,m.home_team,m.away_team,m.home_score,m.away_score,
                s.passes_attempted,s.passes_completed,s.key_passes,s.shots,s.shots_on_target,
                s.tackles,s.interceptions,s.duels_won,s.raw_stats,s.collected_at,
                to_jsonb(ps)-ARRAY['id','appearance_id'] AS additional_statistics
                FROM appearances a JOIN matches m ON m.id=a.match_id
                LEFT JOIN appearance_advanced_stats s ON s.appearance_id=a.id AND s.source=a.source
                LEFT JOIN player_stats ps ON ps.appearance_id=a.id
                WHERE a.player_id=:id AND m.football_season=:season
                ORDER BY m.kickoff_at DESC NULLS LAST,m.id DESC'''), params).mappings().all() if player else []
            injuries = c.execute(text('SELECT source,start_date,end_date,injury_type FROM player_injuries WHERE player_id=:id ORDER BY collected_at DESC'), params).mappings().all() if player else []
            quotation = c.execute(text('''SELECT q.classic_role,q.classic_current,q.captured_at
                FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs r ON r.id=q.run_id
                WHERE q.player_id=:id AND r.season=:season ORDER BY q.captured_at DESC,q.id DESC LIMIT 1'''), params).mappings().first() if player else None
            fantasy = c.execute(text('''SELECT s.classic_role,s.mantra_roles,s.appearances,s.average_rating,
                s.fantasy_average,s.goals,s.goals_conceded,s.penalties_scored,s.penalties_taken,s.penalties_saved,
                s.assists,s.yellow_cards,s.red_cards,s.captured_at FROM fantacalcio_stat_snapshots s
                JOIN fantacalcio_import_runs r ON r.id=s.run_id WHERE s.player_id=:id AND r.season=:season
                ORDER BY s.captured_at DESC,s.id DESC LIMIT 1'''), params).mappings().first() if player else None
            quotations = c.execute(text('''SELECT q.classic_current,q.mantra_current,q.classic_fvm,q.mantra_fvm,q.captured_at
                FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs r ON r.id=q.run_id
                WHERE q.player_id=:id AND r.season=:season ORDER BY q.captured_at,q.id'''), params).mappings().all() if player else []
            complete_calendar=c.execute(text("SELECT EXISTS(SELECT 1 FROM api_football_datasets WHERE season=:season AND kind='fixture' AND league_id<>135)"),params).scalar()
            matches, legacy = choose_matches([dict(r) for r in games],api_calendar=bool(complete_calendar and external_id))
            matches = PlayerParticipationService().complete(c,season,dict(player) if player else None,external_id,
                matches,[dict(r) for r in datasets],[dict(r) for r in injuries])
            from app.services.injury_return_service import report_returns
            report_returns(c, [r['payload'] for r in datasets if r['kind']=='injury'])
            jersey = FootballDisplayService.jersey(c, season, external_id)
        from app.services.rating_comparison_service import RatingComparisonService
        direct_ratings = RatingComparisonService(self.engine).load(season)
        from app.services.vt90_service import Vt90Service
        vt90=Vt90Service(self.engine);vt90_lookup=vt90.load(season,allow_stale=True)
        vt90.enrich(matches+legacy,season,player_id=player_id,lookup=vt90_lookup)
        for match in matches:
            match['diretta_rating'] = direct_ratings.get(RatingComparisonService.key(player_id, match.get('date'), match.get('home_team'), match.get('away_team')))
            match['performance_metrics'] = player_statistics((match.get('raw_stats') or {}).get('api_football') or {}, match)
            match['performance_metrics']['diretta_rating'] = match['diretta_rating']
            for key in ['vt90','vt90_calibrated','vt90_coverage','vt90_status','vt90_is_stale','vt90_calculated_at']:
                match['performance_metrics'][key]=match.get(key)
            for field in ['yellow_cards','red_cards']:
                if match['performance_metrics'].get(field) is not None:match[field]=int(match['performance_metrics'][field])
            match['competition'] = normalize_competition(match.get('competition'))
            match['bonuses'] = match_bonus_counts(match,datasets,(player or {}).get('position'))
        if not profile:
            profile = next((r['payload'].get('player', {}) for r in datasets if r['kind'] == 'player_season'), {})
        for row in datasets:
            if row['kind'] == 'player_season':
                row['payload']['display_metrics'] = player_statistics(row['payload'].get('statistics') or {})
                row['payload']['display_metrics'].update(vt90.season_averages(vt90_lookup,player_id,row.get('league_id'),row.get('external_team_id')))
        from app.services.sofascore_advanced_service import SofascoreAdvancedService
        SofascoreAdvancedService(self.engine).enrich_profile(season,player_id,matches,datasets)
        # Full season aggregates and individual matches have different coverage; never add them together.
        snapshot=vt90.archive_status(season,[{"is_stale":r.get("vt90_is_stale",False),
            "calculated_at":r.get("vt90_calculated_at")} for r in matches+legacy])
        identity = profile_identity(profile, (player or {}).get('name'))
        from app.normalization.player_names import is_abbreviated
        if original_player_name and is_abbreviated(original_player_name):
            from app.services.player_name_service import PlayerNameService
            identity['name'] = PlayerNameService.choose(original_player_name,profile,external_id)
        from app.services.player_avatar_service import PlayerAvatarService
        avatar=PlayerAvatarService.for_player(external_id)
        identity['photo']=avatar['url']
        return {'id': player_id, 'api_player_id': external_id, 'season': season, 'seasons': list(seasons),
                'avatar':avatar,
                'vt90_snapshot':snapshot,
                'player': {**dict(player or {}), **identity, 'id': player_id},
                'summary': summarize(matches),
                'competition_summaries': {name: summarize([r for r in matches if r['competition']==name]) for name in sorted({r['competition'] for r in matches if r['competition']})},
                'matches': matches, 'legacy_matches': legacy,
                'datasets': [dict(r) for r in datasets], 'injuries': [dict(r) for r in injuries],
                'fantacalcio': dict(quotation) if quotation else None,
                'fantasy_statistics': dict(fantasy) if fantasy else None, 'quotations': quotation_changes([dict(r) for r in quotations]), 'jersey': jersey}
