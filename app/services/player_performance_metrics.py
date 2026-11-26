"""Individual fixture indicators from the archived provider object."""
def fixture_indicators(raw):
    source=(raw or {}).get('api_football') or {}
    def value(group,key):
        item=(source.get(group) or {}).get(key)
        return item if isinstance(item,(int,float)) and not isinstance(item,bool) and item>=0 else None
    total,won=value('duels','total'),value('duels','won')
    valid=total is not None and won is not None and won<=total
    return {'passes_attempted':value('passes','total'),'key_passes':value('passes','key'),
            'dribbles_attempted':value('dribbles','attempts'),'dribbles_successful':value('dribbles','success'),
            'duels_total':total,'duels_won':won,'duels_lost':total-won if valid else None,
            'duels_won_percentage':round(100*won/total,1) if valid and total else None,
            'fouls_committed':value('fouls','committed'),'fouls_suffered':value('fouls','drawn')}


def pass_counts(stats):
    """Project convention: API passes.accuracy is the completed-pass count."""
    import math
    def count(value):
        if isinstance(value,bool):return None
        try:
            number=float(value)
            return int(number) if math.isfinite(number) and number>=0 and number.is_integer() else None
        except (ValueError,TypeError):return None
    passes=stats.get('passes') or {}
    total,completed=count(passes.get('total')),count(passes.get('accuracy'))
    if total is not None and completed is not None and completed>total:
        completed=None
    return {'passes_attempted':total,'passes_completed':completed,
        'passes_failed':total-completed if total is not None and completed is not None else None,
        'pass_accuracy_percentage':round(100*completed/total,1) if total and completed is not None else None}
