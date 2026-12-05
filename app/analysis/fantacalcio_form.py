"""Indice di Forma Fantacalcio: matematica pura, senza DB o dipendenze esterne.

Ogni sequenza rappresenta una finestra di calendario e include le assenze.
I gol su rigore sono un sottoinsieme dei gol totali, mai un bonus aggiuntivo.
Un fantavoto già presente ha precedenza sul calcolo dal voto base.
"""
from dataclasses import dataclass
from math import ceil, isfinite
from statistics import fmean
from typing import Sequence


@dataclass(frozen=True)
class BonusRules:
    goal: float = 3.0
    penalty_goal: float = 2.5
    assist: float = 1.0
    penalty_saved: float = 3.0
    yellow_card: float = -0.5
    red_card: float = -1.0
    penalty_missed: float = -3.0
    own_goal: float = -2.0
    goalkeeper_conceded: float = -1.0

    def __post_init__(self):
        if any(not isfinite(float(v)) for v in vars(self).values()):
            raise ValueError('Bonus e malus devono essere numeri finiti.')


@dataclass(frozen=True)
class FantasyMatch:
    match_id: int | str
    played: bool
    base_rating: float | None = None
    fantavoto: float | None = None
    goals: int = 0
    penalty_goals: int = 0
    assists: int = 0
    penalties_saved: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    penalties_missed: int = 0
    own_goals: int = 0
    goals_conceded: int = 0
    is_goalkeeper: bool = False
    without_vote: bool = False

    def __post_init__(self):
        for key in ('base_rating', 'fantavoto'):
            value = getattr(self, key)
            if value is not None and (isinstance(value, bool) or not isfinite(float(value))):
                raise ValueError(f'{key}: voto non valido.')
        for key in ('goals', 'penalty_goals', 'assists', 'penalties_saved',
                    'yellow_cards', 'red_cards', 'penalties_missed', 'own_goals', 'goals_conceded'):
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f'{key}: serve un conteggio intero non negativo.')
        if self.penalty_goals > self.goals:
            raise ValueError('I gol su rigore non possono superare i gol totali.')


def fantasy_vote(match: FantasyMatch, rules: BonusRules = BonusRules()) -> float | None:
    """FV ufficiale se fornito; altrimenti voto base più bonus/malus disponibili."""
    if not match.played:
        return None
    if match.fantavoto is not None:
        return float(match.fantavoto)
    if match.base_rating is None:
        return None  # Un voto mancante non è un voto zero.
    return (
        float(match.base_rating)
        + rules.goal * (match.goals - match.penalty_goals)
        + rules.penalty_goal * match.penalty_goals
        + rules.assist * match.assists
        + rules.penalty_saved * match.penalties_saved
        + rules.yellow_card * match.yellow_cards
        + rules.red_card * match.red_cards
        + rules.penalty_missed * match.penalties_missed
        + rules.own_goal * match.own_goals
        + (rules.goalkeeper_conceded * match.goals_conceded if match.is_goalkeeper else 0.0)
    )


@dataclass(frozen=True)
class WindowResult:
    calendar_games: int
    played: int
    rated: int
    mean: float | None
    presence_factor: float
    score: float | None
    bonus_games: int
    without_vote: int = 0


def calculate_window(matches: Sequence[FantasyMatch], rules: BonusRules = BonusRules()) -> WindowResult:
    """M sulle giocate e F=1 con al massimo una assenza; altrimenti G/(N-1)."""
    n = len(matches)
    if len({m.match_id for m in matches}) != n:
        raise ValueError('La finestra contiene la stessa partita più volte.')
    sv = [m for m in matches if m.played and m.without_vote and m.base_rating is None and m.fantavoto is None]
    played = [m for m in matches if m.played and m not in sv]
    g = len(played)
    votes = [fantasy_vote(m, rules) for m in played]
    known = [v for v in votes if v is not None]
    factor = 0.0 if n == 0 else 1.0 if g >= n - 1 else g / (n - 1)
    # Con G>0 e un voto mancante la media esatta non è conoscibile: non si
    # sostituisce il dato con zero né si gonfia la media escludendo quella gara.
    mean = 0.0 if g == 0 else fmean(known) if len(known) == g else None
    return WindowResult(n, g, len(known), mean, factor,
                        mean * factor if mean is not None else None,
                        sum(m.goals > 0 or m.assists > 0 for m in played), len(sv))


def form_state(recent_score: float | None, delta: float | None) -> str:
    if recent_score is None:
        return 'DA VERIFICARE'
    if delta is None:
        return 'SENZA CONFRONTO'
    delta = round(delta, 10)  # Stabilizza i confronti sui limiti -0.2 e 0.8.
    if recent_score >= 8.0 and delta >= -0.2:
        return 'TOP IN FIRE'
    if delta >= 0.8:
        return 'IN ASCESA'
    if delta <= -0.8:
        return 'IN CALO'
    return 'STABILE'


@dataclass(frozen=True)
class IFFResult:
    iff: float | None
    p_recent: float | None
    delta: float | None
    g_recent: int
    bonus_streak: float
    state: str
    recent: WindowResult
    previous: WindowResult
    provisional: bool


def calculate_iff(recent_matches: Sequence[FantasyMatch], previous_matches: Sequence[FantasyMatch],
                  rules: BonusRules = BonusRules()) -> IFFResult:
    """IFF = P_recente + 0.40 * Delta + 0.35 se bonus in almeno ceil(N/2) gare."""
    if {m.match_id for m in recent_matches} & {m.match_id for m in previous_matches}:
        raise ValueError('Le finestre devono essere consecutive e senza sovrapposizioni.')
    recent = calculate_window(recent_matches, rules)
    previous = calculate_window(previous_matches, rules)
    streak = 0.35 if recent.calendar_games and recent.bonus_games >= ceil(recent.calendar_games / 2) else 0.0
    delta = (recent.score - previous.score
             if recent.score is not None and previous.score is not None and previous.calendar_games else None)
    iff = (recent.score + 0.40 * (delta if delta is not None else 0.0) + streak
           if recent.score is not None else None)
    if recent.played == 0:
        iff = 0.0  # Nessuna presenza recente: niente indice negativo.
    provisional = (recent.rated != recent.played or previous.rated != previous.played
                   or not previous.calendar_games or recent.calendar_games != previous.calendar_games)
    return IFFResult(iff, recent.score, delta, recent.played, streak,
                     form_state(recent.score, delta), recent, previous, provisional)
