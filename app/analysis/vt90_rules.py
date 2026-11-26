"""Auditable VT90 v2 safeguards; no database or provider access."""
from math import sqrt


def goalkeeper_terms(saves, conceded, minutes):
    total=saves+conceded if saves is not None and conceded is not None else None
    percentage=saves/total if total else None
    impact=None
    if conceded is not None:
        impact=(.35 if minutes>=60 else 0.) if conceded==0 else {1:-.10,2:-.45,3:-.90}.get(conceded,-1.40)
    return {'saves_points':.45*sqrt(saves) if saves is not None else None,
            'save_percentage':percentage,'save_percentage_malus':(-.40 if percentage<.60 else 0.) if percentage is not None else None,
            'conceded_points':impact}


def safeguard(score, role, goals, assists, penalties_won, conceded, saved_penalties, key_passes, attacking_midfielder=False):
    """Hard goalkeeper/attacker ceilings; defender/midfielder soft thresholds.

    Soft excess keeps 25%, bounded at threshold + 0.5. A saved penalty raises
    a goalkeeper ceiling by 0.5 rather than removing all protection.
    """
    threshold=None;kind=None;reason=None
    attacking=role=='ATTACCANTE' or attacking_midfielder
    if role=='PORTIERE' and conceded is not None and conceded>=3 and saved_penalties is not None:
        threshold=(6.5 if conceded==3 else 6.)+(.5 if saved_penalties>0 else 0.)
        kind='rigido';reason='portiere_gol_subiti'
    elif attacking and goals==0 and assists==0 and penalties_won==0:
        threshold=7.5 if key_passes is not None and key_passes>=3 else 7.3
        kind='rigido';reason='attacco_senza_bonus'
    elif role=='DIFENSORE' and goals==0 and assists==0 and conceded is not None:
        threshold={0:7.6,1:7.1,2:6.6}.get(conceded,6.)
        kind='attenuato';reason='difensore_senza_gol_assist'
    elif role=='CENTROCAMPISTA' and goals==0 and assists==0:
        threshold=6.8 if conceded is not None and conceded>=3 else 7.6
        kind='attenuato';reason='centrocampista_senza_gol_assist'
    bounded=score;limit=None
    if threshold is not None:
        limit=threshold+(.5 if kind=='attenuato' else 0.)
        if score>threshold:bounded=min(limit,threshold+.25*(score-threshold)) if kind=='attenuato' else threshold
    return bounded,{'tipo':kind,'motivo':reason,'soglia':threshold,'limite_finale':limit,
                    'prima':score,'dopo':bounded,'riduzione':score-bounded}


def calibration_weights(pure, api, diretta, *, automatic=False):
    """External disagreement is a signal, never proof of an individual error.

    Keep the original 60/40 split inside the external component. From an
    upward discrepancy of 0.8 to 1.2, smoothly raise the share from 20 to 45%.
    External references never change the pure rating or its safeguards.
    """
    if api is None and diretta is None:
        return {'algoritmo':1.,'api_football':0.,'diretta':0.},None,None
    reference=.6*api+.4*diretta if api is not None and diretta is not None else api if api is not None else diretta
    difference=pure-reference
    progress=max(0.,min(1.,((abs(difference) if automatic else difference)-.8)/.4))
    external=(.15+.30*progress) if automatic else (.20+.25*progress)
    return {'algoritmo':1.-external,
            'api_football':external*(.6 if diretta is not None else 1.) if api is not None else 0.,
            'diretta':external*(.4 if api is not None else 1.) if diretta is not None else 0.},reference,difference
