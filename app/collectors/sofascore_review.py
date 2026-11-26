"""Small anonymous SofaScore reader for draft suggestions, never player ratings."""
import random,time
from datetime import datetime
from zoneinfo import ZoneInfo

BASE='https://www.sofascore.com/api/v1'
FIELDS={'errorLeadToAGoal':'ERR_MOVIMENTO_GOL','errorLeadToAShot':'ERR_NON_GOL',
        'bigChanceMissed':'GOL_SBAGLIATO_CLAM','penaltyConceded':None,'clearanceOffLine':'SALVATAGGIO_MIRACOLO'}


class SofaReviewUnavailable(RuntimeError):pass


class SofaReviewClient:
    def __init__(self,session=None,sleep=time.sleep,clock=time.monotonic):
        if session is None:
            from curl_cffi import requests
            session=requests.Session(impersonate='chrome',headers={'Accept':'application/json','Referer':'https://www.sofascore.com/','Origin':'https://www.sofascore.com'})
        self.session=session;self.sleep=sleep;self.clock=clock;self.next_request=0.

    def get(self,path):
        wait=self.next_request-self.clock()
        if wait>0:self.sleep(wait)
        try:
            response=self.session.get(BASE+path,timeout=25)
            if response.status_code!=200:raise SofaReviewUnavailable(f'HTTP {response.status_code}')
            data=response.json()
            if not isinstance(data,dict):raise SofaReviewUnavailable('Risposta JSON non valida')
            return data
        except SofaReviewUnavailable:raise
        except Exception as error:raise SofaReviewUnavailable(type(error).__name__) from error
        finally:self.next_request=self.clock()+random.uniform(2.,3.5)

    def season_id(self,season):
        short=season[2:4]+'/'+season[-2:];full=season.replace('-','/')
        records=self.get('/unique-tournament/23/seasons').get('seasons') or []
        match=next((s for s in records if s.get('year') in {short,full}),None)
        if not match:raise SofaReviewUnavailable('Stagione non disponibile su SofaScore')
        return int(match['id'])

    def round(self,season_id,number):
        return self.get(f'/unique-tournament/23/season/{int(season_id)}/events/round/{int(number)}').get('events') or []

    def fixture(self,event):
        fid=int(event['id']);lineups=self.get(f'/event/{fid}/lineups')
        if not isinstance(lineups.get('home'),dict) or not isinstance(lineups.get('away'),dict):raise SofaReviewUnavailable('Formazioni non disponibili')
        incidents=self.get(f'/event/{fid}/incidents')
        result=extract_facts(event,lineups,incidents)
        if not result['coverage']:raise SofaReviewUnavailable('Statistiche individuali non disponibili')
        return result


def extract_facts(event,lineups,incidents):
    """One candidate per occurrence, with conservative penalty attribution.

    Big chances are suggestions, not proof of a glaring miss. A goal error and
    a shot error may overlap; never confirm both without human verification.
    """
    penalties=[]
    for i in incidents.get('incidents') or []:
        kind=i.get('incidentType');cls=str(i.get('incidentClass') or '').casefold()
        is_penalty=i.get('from')=='penalty' or 'penalty' in cls or 'penalty' in str(kind).casefold()
        if is_penalty and kind not in {'varDecision','card','substitution'}:
            outcome='goal' if kind=='goal' else 'not_goal' if kind in {'penalty','penaltyMissed','missedPenalty','penaltySaved'} else None
            if outcome:penalties.append({'id':i.get('id'),'is_home':i.get('isHome'),'outcome':outcome,'minute':i.get('time'),'extra':i.get('addedTime')})
    facts=[];seen=set();coverage=[]
    for side in ['home','away']:
        team=(event.get(side+'Team') or {}).get('name')
        for member in (lineups.get(side) or {}).get('players') or []:
            player=member.get('player') or {};stats=member.get('statistics') or {};minutes=stats.get('minutesPlayed')
            pid=player.get('id')
            if not isinstance(pid,int) or pid in seen or not isinstance(minutes,(int,float)) or minutes<=0:continue
            seen.add(pid)
            for key,default_code in FIELDS.items():
                count=stats.get(key)
                if isinstance(count,(int,float)) and not isinstance(count,bool) and 0<=count<=30 and int(count)==count:coverage.append(str(pid)+':'+key)
                if isinstance(count,bool) or not isinstance(count,(int,float)) or count<1 or count>30 or int(count)!=count:continue
                code=default_code;evidence={};warnings=[]
                if key=='errorLeadToAGoal' and (member.get('position') or player.get('position'))=='G':code='ERR_PORTIERE_GOL'
                if key=='bigChanceMissed':warnings.append('Grande occasione mancata: verificare che sia clamorosa prima di confermare.')
                if key in {'errorLeadToAGoal','errorLeadToAShot'} and (stats.get('errorLeadToAGoal') or 0)>0 and (stats.get('errorLeadToAShot') or 0)>0:warnings.append('Possibile sovrapposizione fra errore sul gol ed errore sul tiro.')
                if key=='penaltyConceded':
                    choices=[p for p in penalties if p['is_home'] is (side!='home')]
                    if len(choices)==1 and count==1:
                        evidence=choices[0];code='RIGORE_CAUSATO_GOL' if evidence['outcome']=='goal' else 'RIGORE_CAUSATO_NO_GOL'
                        warnings.append('Associazione per unico rigore avversario: verificare il responsabile del fallo.')
                    else:warnings.append('Esito del singolo rigore da verificare: non attribuito automaticamente.')
                for occurrence in range(1,int(count)+1):
                    facts.append({'source_player_id':pid,'player_name':player.get('name') or 'Giocatore','team':team,'position':member.get('position') or player.get('position'),
                        'stat_key':key,'raw_count':int(count),'occurrence':occurrence,'code':code,'penalty':evidence,'warnings':warnings})
    date=datetime.fromtimestamp(event['startTimestamp'],ZoneInfo('Europe/Rome')).date().isoformat()
    from app.services.sofascore_advanced_service import extract_players
    advanced=extract_players(lineups)
    for player in advanced:player['team']=event[player.pop('side')+'Team']['name']
    return {'event_id':int(event['id']),'home':event['homeTeam']['name'],'away':event['awayTeam']['name'],'date':date,'facts':facts,'coverage':coverage,'advanced_players':advanced}
