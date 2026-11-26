"""Build optimizer inputs from canonical API rosters, grids and dated absences."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.analysis.api_lineup_optimizer import SquadPlayer, MatchHistory, optimize_lineup, score_player
from app.services.roster_identity_service import RosterIdentityService
from app.services.football_display_service import FootballDisplayService, FINISHED
from app.services.form_availability_service import FormAvailabilityService
from app.services.player_form_service import PlayerFormService
from app.normalization.team_names import same_team


def slots_for(shape):
    try:lines=[int(v) for v in shape.split('-')]
    except (ValueError,AttributeError):return []
    if sum(lines)!=10 or len(lines)<3 or any(v<1 or v>5 for v in lines):return []
    slots=['goalkeeper']
    for index,size in enumerate(lines):
        if index==0:
            line=['centre_back']*size
            if size>=4:line[0],line[-1]='left_back','right_back'
        elif index==len(lines)-1:
            line=['centre_forward']*size
            if size>=3:line[0],line[-1]='left_winger','right_winger'
        elif size==1:line=['attacking_midfield' if index==len(lines)-2 and index>1 else 'defensive_midfield']
        elif index==len(lines)-2 and len(lines)>3 and size<=3:
            line=['attacking_midfield']*size
            if size==3:line[0],line[-1]='left_winger','right_winger'
        elif index==1 and len(lines)>3 and size==2:line=['defensive_midfield']*2
        else:
            line=['central_midfield']*size
            if size>=4:
                line[0],line[-1]=('left_wing_back','right_wing_back') if lines[0]==3 else ('left_midfield','right_midfield')
        slots.extend(line)
    return slots


def forced_absence(reason):
    reason=str(reason or '').casefold()
    if any(t in reason for t in ['suspend','suspension','squalific','red card','yellow cards']):return 'SQUALIFICATO'
    medical=['injur','muscle','knee','ankle','calf','shoulder','back','foot','hip','leg','broken','wound','groin','hernia','achilles','illness','abdominal','strain','hamstring','toe','heart','health','contusion','knock','sprain','tendon','concussion','fractur','virus','surgery','operation']
    return 'INFORTUNATO' if any(t in reason for t in medical) else None


class ApiTeamAnalysisService:
    MODEL_VERSION='api_lineup_v2_incremental_two_views'
    def __init__(self,engine=None):self.engine=engine or default_engine

    def analyze(self,team_name,season,formation='auto',competition=None,official_only=False,friendlies_only=False,**kwargs):
        roster=RosterIdentityService.team(RosterIdentityService(self.engine).load(season),team_name)
        if roster is None:raise ValueError('Rosa API-Football non disponibile per questa squadra e stagione.')
        tid=roster['team']['id'];members=roster['members'];external={p['api_player_id']:pid for pid,p in members.items()}
        with self.engine.connect() as c:
            rows=FootballDisplayService._rows(c,season,['fixture','fixture_detail','injury','sidelined'],tid)
            # Sidelined records can be player-scoped without a team ID.
            periods=[dict(r) for r in c.execute(text("SELECT external_player_id,payload FROM api_football_datasets WHERE season=:season AND kind='sidelined' AND external_player_id=ANY(:ids)"),{'season':season,'ids':list(external)}).mappings()]
            stored=[dict(r) for r in c.execute(text("""SELECT a.player_id,a.match_id,a.starter,a.minutes,a.absence_status,a.played,COALESCE(x.external_id,CASE WHEN m.external_source='api_football' THEN m.external_id END) AS external_id FROM appearances a
                JOIN matches m ON m.id=a.match_id LEFT JOIN match_external_identities x ON x.match_id=m.id AND x.source='api_football' WHERE a.source='api_football' AND m.football_season=:season
                AND a.player_id=ANY(:ids)"""),{'season':season,'ids':list(members)}).mappings()]
            dated=[dict(r) for r in c.execute(text('''SELECT player_id,status,start_date,end_date FROM player_availability_events
                WHERE player_id=ANY(:ids)'''),{'ids':list(members)}).mappings()]
        now=datetime.now(timezone.utc);cutoff=now.timestamp()
        def chosen(p):
            league=p.get('league') or {};name=league.get('name') or ''
            friendly='friendl' in name.casefold() or 'amichevol' in name.casefold()
            return (not competition or competition.casefold() in name.casefold()) and (not official_only or not friendly) and (not friendlies_only or friendly)
        fixtures={r['external_fixture_id']:r for r in rows if r['kind']=='fixture' and chosen(r['payload'])}
        past=sorted([r for r in fixtures.values() if r['payload'].get('fixture',{}).get('status',{}).get('short') in FINISHED
            and PlayerFormService._timestamp(r['payload']['fixture'].get('date'))<cutoff],key=lambda r:r['payload']['fixture'].get('date') or '',reverse=True)
        future=sorted([r for r in fixtures.values() if r['payload'].get('fixture',{}).get('status',{}).get('short') in {'NS','TBD'} and PlayerFormService._timestamp(r['payload']['fixture'].get('date'))>=cutoff],key=lambda r:r['payload']['fixture'].get('date') or '')
        target=future[0]['payload'] if future else None
        details={r['external_fixture_id']:r['payload'] for r in rows if r['kind']=='fixture_detail'}
        absences=defaultdict(dict)
        for row in rows:
            if row['kind']!='injury':continue
            p=row['payload'];pid=external.get((p.get('player') or {}).get('id'))
            if pid is None:continue
            reason=str(p.get('player',{}).get('reason') or '').casefold()
            forced=forced_absence(reason)
            if forced and p.get('player',{}).get('type')!='Questionable':absences[pid][row['external_fixture_id']]=forced
        by_fixture={(r['player_id'],str(r['external_id'])):r for r in stored}
        medical=defaultdict(list)
        for p in periods:medical[external.get(p['external_player_id'])].append(p['payload'])
        statuses=FormAvailabilityService().load(list(members),as_of=now)
        role_votes=defaultdict(Counter);observations=[];players=[];profile_context={}
        for recency,match in enumerate(past):
            fid=match['external_fixture_id'];payload=details.get(fid,{})
            lineup=next((l for l in payload.get('lineups',[]) if l.get('team',{}).get('id')==tid),None)
            if not lineup:continue
            shape=lineup.get('formation');slots=slots_for(shape)
            if len(slots)!=11:continue
            if len(observations)<5:observations.append({'formation':shape,'date':match['payload']['fixture']['date'],'fixture_id':fid,'source':'api_football'})
            sizes=[1]+[int(n) for n in shape.split('-')]
            for item in lineup.get('startXI',[]):
                raw=item.get('player') or {};pid=external.get(raw.get('id'));grid=raw.get('grid')
                if pid is None or not grid:continue
                try:
                    line,col=map(int,grid.split(':'));slot=sum(sizes[:line-1])+col-1
                    if not 1<=line<=len(sizes) or not 1<=col<=sizes[line-1]:continue
                    role=slots[slot]
                except (ValueError,IndexError):continue
                if recency<10:role_votes[pid][role]+=10-recency
        for pid,member in members.items():
            votes=role_votes[pid]
            fallback={'goalkeeper':'goalkeeper','defender':'centre_back','midfielder':'central_midfield','forward':'centre_forward'}.get(member.get('position'),'central_midfield')
            ordered=[role for role,_ in votes.most_common()]
            primary=ordered[0] if ordered else fallback
            availability=statuses.get(pid,{})
            available=availability.get('availability_status')!='unavailable'
            proof=[e for e in availability.get('availability_evidence',[]) if e.get('status')=='unavailable']
            if proof and all(e.get('kind')=='fixture_report' and forced_absence(e.get('reason')) is None for e in proof):available=True
            reason=availability.get('availability_reason') or ''
            if not available and target:
                ends=[e.get('end_date') for e in availability.get('availability_evidence',[]) if e.get('status')=='unavailable']
                if ends and all(ends) and all(str(end)[:10]<target['fixture']['date'][:10] for end in ends):available=True
                if target['fixture']['id'] in absences[pid]:available=False
            history=[];played_dates=[]
            observed_dates=[m['payload']['fixture']['date'][:10] for m in past if (pid,str(m['external_fixture_id'])) in by_fixture]
            joined=min(observed_dates) if observed_dates else None
            for match in past:
                fid=match['external_fixture_id'];record=by_fixture.get((pid,str(fid)))
                if record and (record.get('played') or (record.get('minutes') or 0)>0):played_dates.append(match['payload']['fixture']['date'][:10])
            for match in past:
                fid=match['external_fixture_id'];day=match['payload']['fixture']['date'][:10]
                if joined is None or day<joined:continue
                record=by_fixture.get((pid,str(fid))) or {}
                minutes=int(record.get('minutes') or 0)
                if record.get('starter') is True:state='TITOLARE'
                elif record.get('played') or minutes>0:state='PANCHINA'
                else:
                    state=absences[pid].get(fid)
                    if not state:
                        state=next(('SQUALIFICATO' for e in dated if e['player_id']==pid and e['status']=='suspended' and e['start_date']<=day and (not e['end_date'] or e['end_date']>=day)),None)
                    if not state:
                        for period in medical[pid]:
                            if forced_absence(period.get('type'))!='INFORTUNATO':continue
                            start,end=period.get('start'),period.get('end')
                            if start and start<=day and (end and end>=day or not end and not any(start<=played<=day for played in played_dates)):
                                state='INFORTUNATO';break
                    if not state:
                        status=str(record.get('absence_status') or '').casefold()
                        state='SQUALIFICATO' if 'squal' in status or 'suspend' in status else 'INFORTUNATO' if 'injur' in status or 'infortun' in status else 'PANCHINA'
                history.append(MatchHistory(int(fid),state,minutes))
            players.append(SquadPlayer(pid,member['name'],primary,ordered[1:],available,50.0,history))
            current_status='active' if available else 'suspended' if any(s in reason.casefold() for s in ['squal','suspend','cartellin']) else 'injured'
            profile_context[pid]={'player_id':pid,'player':member['name'],'display_name':member['name'],'position':member['position'],
                'tactical_position':primary,'tactical_positions':ordered or [fallback],'tactical_source':'api_football_grid' if ordered else 'api_football_position',
                'current_status':current_status,'availability_reason':reason,'available_next':available,'role_observed':bool(ordered)}
        shapes=[r['formation'] for r in observations]
        fallback_shape=not bool(shapes)
        if formation not in {None,'auto'}:shapes=[formation]
        elif not shapes:shapes=['4-3-3']
        formation_slots={shape:slots_for(shape) for shape in shapes}
        optimized=optimize_lineup(players,shapes,formation_slots)
        recent_optimized=optimize_lineup(players,shapes,formation_slots,score_mode='recent')
        scores=optimized['scores'];predictions=[]
        for player in players:
            active=[r for r in player.storico_partite if r.stato not in {'INFORTUNATO','SQUALIFICATO'}]
            s=scores.get(player.id)
            base=s['score_base'] if s else 0.0
            def percentage(rows,field):
                if not rows:return 0.0
                return round(100*sum(r.stato=='TITOLARE' for r in rows)/len(rows),1) if field=='starts' else round(100*sum(min(90,r.minuti_giocati) for r in rows)/(90*len(rows)),1)
            context=profile_context[player.id]
            predictions.append({**context,'starter_probability':round(base,2),'base_probability':round(s['score_raw'],2) if s else 0.0,
                'score_kind':'starting_score_not_calibrated_probability','sample_size':len(active),'current_team_sample_size':len(active),
                'confidence':round(min(1,len(active)/10)*100,1),'confidence_label':'storico convocabile' if active else 'prior iniziale',
                'prior_score':player.prior_score,'return_multiplier':s['return_multiplier'] if s else None,'emergency_multiplier':s['emergency_multiplier'] if s else None,
                'hierarchy_score':round(s['hierarchy_score'],2) if s else None,'recent_score':round(s['recent_score'],2) if s else None,
                'starts_3':percentage(active[:3],'starts'),'minutes_3':percentage(active[:3],'minutes'),
                'starts_10':percentage(active[:10],'starts'),'minutes_10':percentage(active[:10],'minutes'),
                'recent_starts':percentage(active[:4],'starts'),'minutes_5':percentage(active[:4],'minutes'),
                'appearances_10':round(100*sum(r.minuti_giocati>0 for r in active[:10])/len(active[:10]),1) if active else 0,
                'score_breakdown':s,'model_version':self.MODEL_VERSION})
        prediction_by_id={r['player_id']:r for r in predictions}
        abbreviations={'goalkeeper':'GK','left_back':'LB','right_back':'RB','centre_back':'CB','left_wing_back':'LWB','right_wing_back':'RWB','central_midfield':'CM','defensive_midfield':'DM','attacking_midfield':'AM','left_midfield':'LM','right_midfield':'RM','left_winger':'LW','right_winger':'RW','centre_forward':'CF'}
        def make_lineup(model,mode):
            def player_row(pid):
                row=dict(prediction_by_id[pid]);score=model['scores'].get(pid)
                if score:
                    row.update(starter_probability=round(score['score_base'],2),base_probability=round(score['score_raw'],2),score_breakdown=score)
                row['score_mode']=mode
                return row
            starters=[{**player_row(a['player_id']),'lineup_slot':abbreviations.get(a['slot'],a['slot']),
                'lineup_slot_index':a['slot_index'],'role_fallback':a['fit']<1,'role_fit_multiplier':a['fit'],
                'assignment_score':round(a['slot_score'],3)} for a in model['assignments']]
            selected={r['player_id'] for r in starters}
            history={'formation':model.get('formation'),'history':observations,'latest_observation_date':observations[0]['date'][:10] if observations else None,
                'source':'api_football','sample_size':len(observations),'coverage':{'eligible_matches':len(past),'matches_with_formation':len(observations)}}
            return {'team':team_name,'formation':model.get('formation') or shapes[0],'starters':starters,
                'reserves':[player_row(p['player_id']) for p in predictions if p['available_next'] and p['player_id'] not in selected],
                'shortages':{'unfilled':11-len(starters)} if len(starters)<11 else {},
                'average_probability':round(sum(r['starter_probability'] for r in starters)/len(starters),2) if starters else 0,
                'score_mode':mode,'window':4 if mode=='recent' else 10,
                'model_weights':{'recent':1.0} if mode=='recent' else {'hierarchy':.55,'recent':.45},
                'formation_analysis':history,'formation_is_fallback':fallback_shape,'formation_status':'insufficient_data' if fallback_shape else 'historical_evidence',
                'formation_source':'api_football','formation_selection_reason':model['reason'],
                'optimization':{k:v for k,v in model.items() if k not in {'scores','assignments'}}}
        lineup=make_lineup(optimized,'combined')
        recent_lineup=make_lineup(recent_optimized,'recent')
        next_match={'home_team':target['teams']['home']['name'],'away_team':target['teams']['away']['name'],'kickoff_at':target['fixture']['date'],'external_match_id':str(target['fixture']['id'])} if target else None
        return {'algorithm_version':self.MODEL_VERSION,'team':team_name,'season':season,'lineup':lineup,
            'recent_lineup':recent_lineup,'predictions':predictions,'alternatives':lineup['reserves'][:7],
            'active_injuries':[p for p in predictions if p['current_status']=='injured'],
            'active_availability':[p for p in predictions if p['current_status']=='suspended'],
            'players_analyzed':len(players),'alerts':[],'next_match':next_match,'schedule_load':None,
            'data_quality':{'source':'api_football','legacy_records':[],'possible_duplicate_groups':[]}}
