"""Esempio eseguibile: .venv/bin/python iff_demo.py"""
from dataclasses import asdict
import json
from app.analysis.fantacalcio_form import FantasyMatch, calculate_iff


def profiles():
    return {
        'Bomber continuo': (
            [FantasyMatch(f'b-r-{i}',True,base_rating=6.2,goals=1) for i in range(3)],
            [FantasyMatch(f'b-p-{i}',True,base_rating=6.0,goals=1) for i in range(3)]),
        'Sorpresa in esplosione': (
            [FantasyMatch(f's-r-{i}',True,base_rating=6.5,goals=1 if i<2 else 0) for i in range(3)],
            [FantasyMatch(f's-p-{i}',True,base_rating=5.8) for i in range(3)]),
        'Mediano in leggera ripresa': (
            [FantasyMatch(f'm-r-{i}',True,base_rating=6.3) for i in range(3)],
            [FantasyMatch(f'm-p-{i}',True,base_rating=5.5) for i in range(3)]),
    }


def demo():
    results=[]
    for player,(recent,previous) in profiles().items():
        result=calculate_iff(recent,previous)
        results.append({'player':player,'iff':round(result.iff,4),'p_recent':round(result.p_recent,4),
            'delta':round(result.delta,4),'g_recent':result.g_recent,'bonus_streak':result.bonus_streak,'state':result.state})
    return sorted(results,key=lambda row:row['iff'],reverse=True)


if __name__=='__main__':
    print(json.dumps(demo(),indent=2,ensure_ascii=False))
