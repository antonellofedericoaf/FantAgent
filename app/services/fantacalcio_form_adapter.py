"""Convert archived match rows into the standalone IFF model, preserving coverage."""
from app.analysis.fantacalcio_form import FantasyMatch
from app.services.fantasy_fixture_service import count, value

COUNTERS = ('goals','penalty_goals','assists','penalties_saved','yellow_cards',
            'red_cards','penalties_missed','own_goals','goals_conceded')


def fantasy_match(row, extra=None):
    extra = extra or {}
    played = row.get('played') is True or (row.get('minutes') or 0) > 0
    keeper = extra.get('is_goalkeeper') is True or str(row.get('position') or '').casefold() in {'g','p','goalkeeper','portiere'}
    fields = {};missing = []
    for key in COUNTERS:
        observed = count(extra.get(key))
        if observed is None:
            observed = count(row.get(key))
        if observed is None:
            if played and (keeper or key not in {'penalties_saved','goals_conceded'}):missing.append(key)
            observed = 0  # Neutral contribution, with missing coverage explicitly reported.
        fields[key] = observed
    inconsistent=fields['penalty_goals']>fields['goals']
    if fields['goals']==0 and not inconsistent:
        fields['penalty_goals']=0
        missing=[key for key in missing if key!='penalty_goals']
    if inconsistent:
        fields['penalty_goals']=0
        missing.append('goals_inconsistent')
    supplied = value(extra.get('fantavoto'))
    if supplied is None:
        supplied = next((value(row.get(k)) for k in ('fantavoto','fantasy_rating','fantasy_vote') if value(row.get(k)) is not None),None)
    base = None if inconsistent and supplied is None else value(row.get('api_rating',row.get('rating')))
    match = FantasyMatch(row['match_id'],played,base_rating=base,fantavoto=supplied,
                         is_goalkeeper=keeper,without_vote=row.get("api_vote_status")=="sv" and base is None and supplied is None,**fields)
    return match, tuple(missing) if supplied is None else (), 'provided' if supplied is not None else 'api_football_calculated'
