"""Fantacalcio IFF snapshots on consecutive calendar windows, with source coverage."""
from dataclasses import asdict
from app.analysis.fantacalcio_form import BonusRules, FantasyMatch, calculate_iff, calculate_window
from app.services.fantacalcio_form_adapter import fantasy_match
from app.services.fantasy_fixture_service import FantasyFixtureService
from datetime import datetime, timezone
from app.services.player_form_service import PlayerFormService
from app.services.form_availability_service import FormAvailabilityService


class FormSnapshotService(PlayerFormService):
    MODEL_VERSION = 'form_v7_3_explicit_sv'
    DEFAULT_RECENT_WINDOW = 3
    MIN_CONFIDENCE = 0.0
    MIN_AVAILABLE_WEIGHT = 0.0
    TREND_RELEVANCE_POINTS = 0.0
    LOWER_IS_BETTER = {'goals_conceded_per90', 'fouls_committed_per90'}
    WEIGHTS = {**PlayerFormService.WEIGHTS, 'goalkeeper': {
        'average_rating': .40, 'save_percentage': .35,
        'clean_sheet_rate': .15, 'goals_conceded_per90': .10,
    }}

    WEIGHTS = {**WEIGHTS,
        'defender': {'average_rating':.25,'tackles_per90':.18,'interceptions_per90':.18,
                     'duels_won_percentage':.14,'contributions_per90':.10,'key_passes_per90':.10,
                     'fouls_committed_per90':.05},
        'midfielder': {'average_rating':.25,'key_passes_per90':.18,'pass_accuracy':.10,
                       'defensive_actions_per90':.10,'assists_per90':.10,'goals_per90':.10,
                       'dribbles_successful_per90':.08,'duels_won_percentage':.05,'fouls_suffered_per90':.04},
        'forward': {'average_rating':.25,'goals_per90':.25,'assists_per90':.15,
                    'shots_on_target_per90':.15,'key_passes_per90':.08,
                    'dribbles_successful_per90':.08,'fouls_suffered_per90':.04},
    }

    def __init__(self, *args, availability_loader=None, fantasy_loader=None, bonus_rules=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.availability_loader = availability_loader or FormAvailabilityService().load
        from app.services.api_football_stats_service import ApiFootballStatsService
        using_archive=isinstance(self.stats,ApiFootballStatsService) and getattr(self.fixture_loader,'__self__',None) is self
        self.fantasy_loader=fantasy_loader or (FantasyFixtureService().load if using_archive else lambda season:{})
        self.bonus_rules=bonus_rules or BonusRules()

    @classmethod
    def model_metadata(cls):
        return {'version':cls.MODEL_VERSION,'source':'api_football','score_kind':'fantacalcio_iff',
                'formula':'P_recent + 0.40 * (P_recent - P_previous) + bonus_streak',
                'momentum_weight':0.40,'streak_bonus':0.35,'absence_tolerance':1,
                'bonus_rules':asdict(BonusRules()),'base_vote':'api_football',
                'provided_fantavoto_priority':True,'missing_votes_are_not_zero':True,
                'explicit_sv_excluded_from_fantasy_appearances':True}


    def _load_fixtures(self, season):
        from sqlalchemy import text
        from app.database.connection import engine
        fixtures=super()._load_fixtures(season)
        with engine.connect() as c:
            covered=set(c.execute(text("""SELECT DISTINCT a.match_id FROM appearances a
                JOIN matches m ON m.id=a.match_id WHERE a.source='api_football'
                AND a.minutes>0 AND m.football_season=:season"""),{'season':season}).scalars())
        return [{**r,'statistics_available':r['match_id'] in covered} for r in fixtures]

    @staticmethod
    def comparison_sizes(count, window=DEFAULT_RECENT_WINDOW):
        if count < 2:
            return min(count, 1), 0
        span = min(count, 2 * window)
        return (span + 1) // 2, span // 2

    def _metrics(self, *args, **kwargs):
        row = super()._metrics(*args, **kwargs)
        games = args[5] if len(args) > 5 else kwargs['rows']
        played = [r for r in games if (r.get('minutes') or 0) > 0]
        from app.services.vt90_service import Vt90Service
        row.update(Vt90Service.averages(played))
        rated = [r for r in played if r.get('rating') is not None]
        if rated:
            row['average_rating'] = round(sum(r['rating'] * r['minutes'] for r in rated) / sum(r['minutes'] for r in rated), 2)
        expected = row['team_matches'] * 90
        paired = [r for r in played if r.get('saves') is not None and r.get('goals_conceded') is not None]
        attempts = sum(r['saves'] + r['goals_conceded'] for r in paired)
        row['save_percentage'] = round(100 * sum(r['saves'] for r in paired) / attempts, 2) if attempts else None
        row['metric_minutes']['save_percentage'] = min(sum(r['minutes'] for r in paired if r['saves'] + r['goals_conceded'] > 0), expected)
        conceded = [r for r in played if r.get('goals_conceded') is not None]
        minutes = sum(r['minutes'] for r in conceded)
        row['goals_conceded_per90'] = 90 * sum(r['goals_conceded'] for r in conceded) / minutes if minutes else None
        row['metric_minutes']['goals_conceded_per90'] = min(minutes, expected)
        sheet = [r for r in conceded if r['minutes'] >= 60]
        row['clean_sheet_rate'] = 100 * sum(r['goals_conceded'] == 0 for r in sheet) / len(sheet) if sheet else None
        row['metric_minutes']['clean_sheet_rate'] = min(sum(r['minutes'] for r in sheet), expected)
        row['minute_share'] = round(100 * row['minutes'] / expected, 1) if expected else None
        for metric, field in [('dribbles_successful_per90','dribbles_successful'),
                              ('fouls_committed_per90','fouls_committed'),('fouls_suffered_per90','fouls_suffered')]:
            sample = [r for r in played if r.get(field) is not None]
            exposure = sum(r['minutes'] for r in sample)
            row[metric] = round(90 * sum(r[field] for r in sample) / exposure, 4) if exposure else None
            row['metric_minutes'][metric] = min(exposure, expected)
        pairs = [r for r in played if r.get('duels_total') is not None and r.get('duels_won') is not None
                 and 0 <= r['duels_won'] <= r['duels_total']]
        total = sum(r['duels_total'] for r in pairs)
        row['duels_won_percentage'] = round(100 * sum(r['duels_won'] for r in pairs) / total, 2) if total else None
        row['metric_minutes']['duels_won_percentage'] = min(sum(r['minutes'] for r in pairs if r['duels_total'] > 0), expected)
        return row

    def quality(self, row, minimum):
        weights = self.score_weights(row['role'])
        available = sum(w for m, w in weights.items() if row.get(m) is not None)
        expected = row['team_matches'] * 90
        confidence = sum(w * min(1, row['metric_minutes'].get(m, 0) / expected) * min(1, row['metric_minutes'].get(m, 0) / 225) for m, w in weights.items()) * 100 if expected else 0
        if row['minutes'] == 0:
            return 'no_recent_minutes'
        if row['minutes'] < minimum:
            return 'low_minutes'
        if available < self.MIN_AVAILABLE_WEIGHT or confidence < self.MIN_CONFIDENCE * min(1, row['team_matches'] / self.WINDOW):
            return 'low_coverage'
        return 'qualified'

    @staticmethod
    def period(rows):
        dates = [r.get('kickoff_at') or r.get('date') for r in rows]
        return {'from': min(dates) if dates else None, 'to': max(dates) if dates else None}

    @staticmethod
    def window_score(performances, calendar_games):
        n=max(0,int(calendar_games))
        g=len(performances)
        m=sum(performances)/g if g else 0.0
        f=0.0 if n==0 else 1.0 if g>=n-1 else g/(n-1)
        return {'played':g,'calendar_games':n,'mean_performance':m,'presence_factor':f,'score':m*f}

    def build(self, season, window=None, mode='recent', target_date=None, competitions='all'):
        window=max(1,min(int(window or (self.WINDOW if mode=='season' else self.DEFAULT_RECENT_WINDOW)),30))
        if mode not in {'recent','season'}:raise ValueError('Modalita Forma non valida.')
        if competitions not in {'all','official','serie-a'}:raise ValueError('Selezione competizioni non valida.')
        selected_competitions='serie-a' if mode=='season' else competitions
        grouped=self._played_rows(season,target_date=target_date,
            competition='Serie A' if selected_competitions=='serie-a' else None,
            official_only=selected_competitions=='official',include_uncovered=True)
        # Retain the former 0-100 score only for the existing squad optimizer.
        # The visible IFF below uses fantasy votes and never these percentiles.
        match_metrics=[];scored={}
        for (pid,name,team),rows in grouped.items():
            role=self._role(rows[0].get('position'))
            if role not in self.WEIGHTS:continue
            for game in rows:
                if not (game.get('played') is True or (game.get('minutes') or 0)>0):continue
                metric=self._metrics(pid,name,team,game.get('position'),role,[game],team_match_count=1)
                match_metrics.append(metric);scored[(pid,team,game['match_id'])]=metric
        self._score(match_metrics)
        fantasy_data=self.fantasy_loader(season)
        result=[]
        for (pid,name,team),rows in grouped.items():
            role=self._role(rows[0].get('position'))
            if role not in self.WEIGHTS:continue
            count=rows[0]['_team_match_count']
            recent_n=min(window,count);previous_n=min(window,max(0,count-recent_n))
            n=recent_n if mode=='recent' else count
            def select(start,size):return [r for r in rows if start<=r['_team_match_index']<start+size]
            def score(games,size):
                values=[scored[(pid,team,r['match_id'])]['form_score'] or 0.0 for r in games if (pid,team,r['match_id']) in scored]
                return self.window_score(values,size)
            recent_games=select(0,recent_n);previous_games=select(recent_n,previous_n)
            selected=select(0,n)
            current=self._metrics(pid,name,team,rows[0].get('position'),role,selected,team_match_count=n)
            window_result=score(selected,n)
            dates=rows[0].get('_team_fixture_dates',[])
            def period(start,end):
                items=dates[start:end]
                return {'from':min(items) if items else None,'to':max(items) if items else None}
            by_index={r['_team_match_index']:r for r in rows}
            missing=set();sources=set();complete_votes=0
            def calendar(start,size):
                nonlocal complete_votes
                items=[]
                for index in range(start,start+size):
                    game=by_index.get(index)
                    if game is None:
                        items.append(FantasyMatch(f'calendar-{index}',False));continue
                    match,gaps,source=fantasy_match(game,fantasy_data.get((pid,game['match_id'])))
                    items.append(match)
                    if match.played:
                        sources.add(source);missing.update(gaps)
                        if not gaps:complete_votes+=1
                return items
            recent_input=calendar(0,recent_n)
            previous_input=calendar(recent_n,previous_n)
            model=calculate_iff(recent_input,previous_input,self.bonus_rules)
            season_input=[]
            for index in range(count):
                game=by_index.get(index)
                season_input.append(fantasy_match(game,fantasy_data.get((pid,game['match_id'])))[0] if game else FantasyMatch(f'calendar-{index}',False))
            season_value=calculate_window(season_input,self.bonus_rules)
            coverage=rows[0].get('_team_fixture_coverage',[True]*count)
            recent_covered=all(coverage[:recent_n]);previous_covered=all(coverage[recent_n:recent_n+previous_n])
            p_recent=model.p_recent if recent_covered else None
            p_previous=model.previous.score if previous_covered else None
            delta=model.delta if recent_covered and previous_covered else None
            iff=model.iff if recent_covered else None
            if recent_covered and not previous_covered and p_recent is not None:
                iff=0.0 if model.g_recent==0 else p_recent+model.bonus_streak
            from app.analysis.fantacalcio_form import form_state
            status=form_state(p_recent,delta)
            movement='insufficient_data' if delta is None else 'rising' if round(delta,10)>=.8 else 'falling' if round(delta,10)<=-.8 else 'stable'
            rounded=lambda v:round(v,4) if v is not None else None
            confidence=round(100*model.recent.rated/model.g_recent,1) if model.g_recent else 0.0
            current.update(form_score=rounded(iff),iff=rounded(iff),p_recent=rounded(p_recent),delta=rounded(delta),
                g_recent=model.g_recent,bonus_streak=model.bonus_streak,form_state=status,
                season_fantasy_score=rounded(season_value.score) if all(coverage) else None,
                season_fantasy_average=rounded(season_value.mean) if all(coverage) else None,
                season_presence_factor=season_value.presence_factor,
                legacy_performance_score=round(window_result['score'],2),historical_score=rounded(iff),
                mean_performance=rounded(model.recent.mean) if recent_covered else None,
                presence_factor=model.recent.presence_factor,absence_tolerance=1,
                absences=max(0,recent_n-model.g_recent),confidence=confidence,
                sample_status='missing_votes' if iff is None else 'qualified' if model.g_recent else 'no_recent_minutes',
                required_minutes=0,required_confidence=0,
                sample_provisional=count<window*2 or model.provisional or bool(missing) or not all(coverage[:recent_n+previous_n]),
                season_fixture_count=count,mode=mode,window=window,competitions=selected_competitions,period=period(0,n),
                last_observed_at=next((self._date_iso(r) for r in rows if (r.get('minutes') or 0)>0),None),
                comparison_recent_games=recent_n,comparison_previous_games=previous_n,
                comparison_recent_period=period(0,recent_n),comparison_previous_period=period(recent_n,recent_n+previous_n),
                comparison_recent_minutes=sum(r.get('minutes') or 0 for r in recent_games),
                comparison_previous_minutes=sum(r.get('minutes') or 0 for r in previous_games),
                comparison_recent_played=model.g_recent,comparison_previous_played=model.previous.played,
                recent_mean_performance=rounded(model.recent.mean),previous_mean_performance=rounded(model.previous.mean),
                recent_presence_factor=model.recent.presence_factor,previous_presence_factor=model.previous.presence_factor,
                trend_current_score=rounded(p_recent),previous_score=rounded(p_previous) if previous_n else None,
                trend_delta=rounded(delta),trend=movement,
                trend_status='missing_votes' if p_recent is None or previous_n and p_previous is None or not recent_covered or not previous_covered else 'ready' if previous_n else 'not_enough_games',
                without_vote_recent=model.recent.without_vote,without_vote_previous=model.previous.without_vote,
                fantasy_sources=sorted(sources),fantasy_missing_counters=sorted(missing),
                fantasy_complete_matches=complete_votes,bonus_games_recent=model.recent.bonus_games,
                fantasy_vote_samples=model.recent.rated,calendar_coverage_complete=recent_covered and previous_covered,
                model_version=self.MODEL_VERSION,serie_a_score=rounded(iff),
                normalization='fantavoto_points',score_kind='fantacalcio_iff',weights_calibrated=False)
            result.append(current)
        as_of=datetime.fromtimestamp(self._cutoff(target_date),timezone.utc)
        availability=self.availability_loader(list({r['player_id'] for r in result}),as_of=as_of)
        for row in result:
            row.update(availability.get(row['player_id'],{'availability_status':'no_reported_absence'}))
        return sorted(result,key=lambda r:(r['iff'] is not None,r['iff'] if r['iff'] is not None else float('-inf'),r['p_recent'] or 0,r['minutes']),reverse=True)
