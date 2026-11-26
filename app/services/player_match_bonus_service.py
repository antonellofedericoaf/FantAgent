"""Verified per-match bonus/malus counters; penalty goals are a subset of goals."""
from app.normalization.team_names import same_team
def number(value):
    try:return max(0,int(value)) if value is not None else None
    except (ValueError,TypeError):return None


def match_bonus_counts(row, datasets, position=None):
    raw=(row.get('raw_stats') or {}).get('api_football') or {}
    penalty=raw.get('penalty') or {};goals=raw.get('goals') or {}
    extra=row.get('additional_statistics') or {}
    events=[d['payload'] for d in datasets if d['kind']=='fixture_event' and str(d.get('fixture_id'))==str(row.get('api_fixture_id'))]
    scored=[e for e in events if e.get('type')=='Goal' and e.get('detail') not in {'Own Goal','Missed Penalty'}]
    penalties=[e for e in scored if e.get('detail')=='Penalty']
    own_goals=[e for e in events if e.get('type')=='Goal' and e.get('detail')=='Own Goal']
    total=number(row.get('goals'));penalty_goals=number(penalty.get('scored',extra.get('penalty_goals')))
    total=max(total or 0,len(scored)) if total is not None or scored else None
    penalty_goals=max(penalty_goals or 0,len(penalties)) if penalty_goals is not None or penalties else None
    keeper=str((raw.get('games') or {}).get('position') or position or '').casefold() in {'g','p','goalkeeper','portiere'}
    conceded=number(goals.get('conceded')) if keeper else None
    duration=number(row.get('duration_minutes'));minutes=number(row.get('minutes'))
    red=number((raw.get('cards') or {}).get('red',row.get('red_cards')))
    if keeper and conceded is None and row.get('played') and row.get('starter') and duration and minutes is not None and minutes>=duration and red==0:
        team=row.get('player_team')
        if team and same_team(team,row.get('home_team')):conceded=number(row.get('away_score'))
        elif team and same_team(team,row.get('away_team')):conceded=number(row.get('home_score'))
    return {'goals':total,'assists':number(row.get('assists')),
            'penalty_goals':penalty_goals,'penalties_saved':number(penalty.get('saved',extra.get('penalty_saves'))),
            'own_goals':max(number(extra.get('own_goals')) or 0,len(own_goals)) if own_goals or extra.get('own_goals') is not None else None,
            'goals_conceded':conceded}
