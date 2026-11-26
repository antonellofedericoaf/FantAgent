"""Chronological, verified score context from the locally archived API events."""
from collections import defaultdict
import json
from sqlalchemy import text
from app.analysis.voto_tattica90 import conteggio
from app.services.vt90_participation import participation, tactical_roles, no_penalties_awarded


def event_key(event):
    return json.dumps([event.get(k) for k in ('type','detail','team','player','assist','time')],sort_keys=True,ensure_ascii=False)


def fixture_context(payload, events=None):
    """Use a clutch context only when all scoring events reconcile to the score.

    The final score is a completeness check, never a victory/defeat coefficient.
    Own goals advance the opponent's score, using the player's fixture team.
    """
    teams=payload.get('teams') or {}
    home=(teams.get('home') or {}).get('id');away=(teams.get('away') or {}).get('id')
    player_teams={};names={}
    for group in payload.get('players') or []:
        team=group.get('team') or {}
        for item in group.get('players') or []:
            pid=(item.get('player') or {}).get('id')
            if pid is not None:
                player_teams[pid]=team.get('id');names[pid]=team.get('name')
    for lineup in payload.get('lineups') or []:
        team=lineup.get('team') or {}
        for item in (lineup.get('startXI') or [])+(lineup.get('substitutes') or []):
            pid=(item.get('player') or {}).get('id')
            if pid is not None and pid not in player_teams:
                player_teams[pid]=team.get('id');names[pid]=team.get('name')
    unique={event_key(e):e for e in (events if events is not None else payload.get('events') or [])}
    ordered=sorted(unique.values(),key=lambda e:(conteggio((e.get('time') or {}).get('elapsed')) or 0,conteggio((e.get('time') or {}).get('extra')) or 0))
    result=defaultdict(lambda:{'goals':[],'assists':[],'direct_red':0,'second_yellow':0})
    score={home:0,away:0};valid=bool(home is not None and away is not None and home!=away)
    penalties_against=defaultdict(int)
    for event in ordered:
        pid=(event.get('player') or {}).get('id');kind=str(event.get('type') or '').casefold()
        detail=str(event.get('detail') or '').casefold()
        side=(event.get('team') or {}).get('id')
        if kind=='card':
            if 'second yellow' in detail or 'yellow-red' in detail or 'yellow red' in detail:result[pid]['second_yellow']+=1
            elif 'red' in detail:result[pid]['direct_red']+=1
        if kind!='goal' or detail=='missed penalty':continue
        if 'shootout' in str(event.get('comments') or '').casefold():continue
        if conteggio((event.get('time') or {}).get('elapsed')) is None:valid=False
        own=detail=='own goal'
        if own:
            culprit=player_teams.get(pid)
            if culprit in (home,away):side=away if culprit==home else home
            else:valid=False;continue
        if side not in (home,away):valid=False;continue
        opponent=away if side==home else home
        context={'gol_fatti_prima':score[side],'gol_subiti_prima':score[opponent],'su_rigore':detail=='penalty'}
        if not own:
            result[pid]['goals'].append(context)
            assist=(event.get('assist') or {}).get('id')
            if assist is not None:result[assist]['assists'].append({**context,'su_rigore':False})
        if detail=='penalty':penalties_against[opponent]+=1
        score[side]+=1
    final=payload.get('goals') or {}
    valid=valid and final.get('home')==score.get(home) and final.get('away')==score.get(away)
    return {'players':dict(result),'player_teams':player_teams,'team_names':names,
        'clutch_complete':valid,'penalties_against':dict(penalties_against),
        'on_pitch':participation(payload,ordered,player_teams,valid),'tactical_roles':tactical_roles(payload),
        'no_penalties_awarded_teams':sorted(no_penalties_awarded(payload,ordered,valid)),
        'league_id':(payload.get('league') or {}).get('id'),
        'round':(payload.get('league') or {}).get('round'),
        'duration':((payload.get('fixture') or {}).get('status') or {}).get('elapsed')}


class Vt90ContextService:
    def __init__(self,engine):self.engine=engine

    def load(self,season):
        with self.engine.connect() as c:
            rows=c.execute(text("SELECT kind,external_fixture_id,payload FROM api_football_datasets WHERE season=:season AND kind IN ('fixture_detail','fixture_event') ORDER BY id"),{'season':season}).mappings().all()
        payloads={};events=defaultdict(list)
        for row in rows:
            fid=str(row['external_fixture_id'])
            if row['kind']=='fixture_detail':payloads[fid]=row['payload']
            else:events[fid].append(row['payload'])
        return {fid:fixture_context(payload,events.get(fid)) for fid,payload in payloads.items()}
