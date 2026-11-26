"""Verified on-pitch goals and tactical roles from a fixture's local timeline."""
from collections import defaultdict
from app.analysis.voto_tattica90 import conteggio


def clock(event):
    time=event.get('time') or {};minute=conteggio(time.get('elapsed'));extra=conteggio(time.get('extra'))
    return (minute,extra or 0) if minute is not None else None


def tactical_roles(payload):
    # Only explicit grids in a formation with an unambiguous attacking line.
    layouts={'4-2-3-1':(4,{2}),'3-4-2-1':(4,{1,2}),
             '4-3-1-2':(4,{1}),'4-1-2-1-2':(5,{1}),'4-4-1-1':(4,{1})}
    result={}
    for lineup in payload.get('lineups') or []:
        shape=lineup.get('formation');rule=layouts.get(shape)
        if not rule:continue
        sizes=[1]+[int(x) for x in shape.split('-')]
        members=lineup.get('startXI') or [];grids={};valid=len(members)==11
        for item in members:
            player=item.get('player') or {}
            try:row,col=map(int,str(player.get('grid')).split(':'))
            except (TypeError,ValueError):valid=False;break
            if row<1 or row>len(sizes) or col<1 or col>sizes[row-1] or (row,col) in grids:valid=False;break
            grids[row,col]=player.get('id')
        if valid:
            for (row,col),pid in grids.items():
                if pid is not None and row==rule[0] and col in rule[1]:result[pid]='attacking_midfield'
    return result


def participation(payload,events,player_teams,complete):
    """Unknown/contradictory boundaries are never treated as a full match.

    A goal at exactly a substitution/red-card timestamp is ambiguous. Nominal
    minute differences allow a two-minute rounding tolerance, but do not
    infer an entry solely by subtracting minutes from the end of the match.
    """
    teams=payload.get('teams') or {};home=(teams.get('home') or {}).get('id');away=(teams.get('away') or {}).get('id')
    duration=conteggio(((payload.get('fixture') or {}).get('status') or {}).get('elapsed'))
    stats={};starters=set()
    for line in payload.get('lineups') or []:
        starters.update((i.get('player') or {}).get('id') for i in line.get('startXI') or [])
    for group in payload.get('players') or []:
        for member in group.get('players') or []:
            pid=(member.get('player') or {}).get('id');items=member.get('statistics') or []
            stat=items[0] if items else {};games=stat.get('games') or {};stats[pid]=stat
            if games.get('substitute') is False:starters.add(pid)
    entries=defaultdict(list);exits=defaultdict(list);reds=defaultdict(list);goals=[];bad=set()
    for e in events:
        kind=str(e.get('type') or '').casefold();detail=str(e.get('detail') or '').casefold()
        pid=(e.get('player') or {}).get('id');side=(e.get('team') or {}).get('id');time=clock(e)
        if kind in {'subst','substitution'}:
            incoming=(e.get('assist') or {}).get('id')
            for person in [pid,incoming]:
                if time is None or person is None or (person in player_teams and player_teams[person]!=side):bad.add(person)
            exits[pid].append(time);entries[incoming].append(time)
        elif kind=='card' and ('red' in detail or 'second yellow' in detail):reds[pid].append(time)
        elif kind=='goal' and detail!='missed penalty' and 'shootout' not in str(e.get('comments') or '').casefold():
            if detail=='own goal':
                culprit=player_teams.get(pid);side=away if culprit==home else home if culprit==away else None
            goals.append((side,time))
    result={}
    for pid,side in player_teams.items():
        info={'goals_conceded':None,'reason':'presenza_non_documentata','entry':None,'exit':None}
        result[pid]=info;stat=stats.get(pid) or {};games=stat.get('games') or {};minutes=conteggio(games.get('minutes'))
        if not complete or side not in {home,away} or duration is None or minutes is None or minutes<=0:continue
        conceded_side=away if side==home else home
        against=[time for scoring,time in goals if scoring==conceded_side]
        if not against:
            info.update(goals_conceded=0,reason='nessun_gol_avversario');continue
        if pid in bad:continue
        ent=entries.get(pid,[]);out=exits.get(pid,[]);red=reds.get(pid,[])
        if any(t is None for t in ent+out+red) or len(ent)>1 or len(out)>1 or len(red)>1:continue
        raw_red=conteggio((stat.get('cards') or {}).get('red'))
        if raw_red is not None and raw_red>0 and not red:continue
        if pid in starters:
            if ent:continue
            start=(0,0)
        else:
            if len(ent)!=1:continue
            start=ent[0]
        ends=out+red
        if ends:end=min(ends)
        elif minutes>=duration-start[0]-2:end=(duration,10000)
        else:continue
        nominal=end[0]-start[0]
        if end<=start or abs(nominal-minutes)>2:continue
        if any(t is None for t in against):continue
        if any(t==start or (end[1]!=10000 and t==end) for t in against):
            info.update(reason='gol_al_confine_della_presenza',entry=start,exit=end);continue
        info.update(goals_conceded=sum(start<t<end for t in against),reason='formazione_e_cronologia',entry=start,exit=end)
    return result


def no_penalties_awarded(payload,events,score_complete):
    """Documented absence from a completed, score-reconciled match timeline.

    A null player penalty counter alone proves nothing. A recorded award,
    missed/saved attempt, VAR confirmation or contradictory positive player
    statistic prevents absence inference for the affected team.
    """
    status=((payload.get('fixture') or {}).get('status') or {}).get('short')
    if not score_complete or status not in {'FT','AET','PEN'} or not isinstance(payload.get('events'),list):return set()
    teams=payload.get('teams') or {};ids={(teams.get(s) or {}).get('id') for s in ['home','away']}
    if None in ids or len(ids)!=2:return set()
    candidates=set(ids)
    for event in events:
        if 'shootout' in str(event.get('comments') or '').casefold():continue
        kind=str(event.get('type') or '').casefold();detail=str(event.get('detail') or '').casefold();side=(event.get('team') or {}).get('id')
        if kind=='goal' and detail in {'penalty','missed penalty'}:
            if side not in ids:return set()
            candidates.discard(side)
        if kind=='var' and 'penalty' in detail and 'confirmed' in detail:return set()
    for group in payload.get('players') or []:
        side=(group.get('team') or {}).get('id')
        if side not in ids:continue
        opponent=next(i for i in ids if i!=side)
        for item in group.get('players') or []:
            for stats in item.get('statistics') or []:
                penalty=stats.get('penalty') or {}
                if any((conteggio(penalty.get(k)) or 0)>0 for k in ['won','scored','missed']):candidates.discard(side)
                if any((conteggio(penalty.get(k)) or 0)>0 for k in ['commited','saved']):candidates.discard(opponent)
    return candidates
