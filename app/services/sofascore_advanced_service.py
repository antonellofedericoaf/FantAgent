"""Archived optional source metrics for presentation and bounded VT90 inputs."""
import json,math
from datetime import date
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database.connection import engine as default_engine
from app.normalization.season import football_season_date_range
from app.normalization.team_names import same_team

# label, unit, aggregation. Counts/expected values sum; speed uses the maximum.
GROUPS=[('Occasioni e finalizzazione',[
 ('expectedGoals','Gol attesi · xG','', 'sum'),('expectedGoalsOnTarget','xG dei tiri in porta · xGOT','','sum'),
 ('hitWoodwork','Pali e traverse','','sum'),('blockedScoringAttempt','Tiri murati dagli avversari','','sum')]),
 ('Creazione e distribuzione',[
 ('expectedAssists','Assist attesi · xA','','sum'),('bigChanceCreated','Grandi occasioni create','','sum'),
 ('totalCross','Cross tentati','','sum'),('accurateCross','Cross precisi','','sum'),
 ('totalLongBalls','Lanci lunghi tentati','','sum'),('accurateLongBalls','Lanci lunghi precisi','','sum'),
 ('totalOwnHalfPasses','Passaggi nella propria metà campo','','sum'),('accurateOwnHalfPasses','Precisi nella propria metà campo','','sum'),
 ('totalOppositionHalfPasses','Passaggi nella metà campo avversaria','','sum'),('accurateOppositionHalfPasses','Precisi nella metà campo avversaria','','sum')]),
 ('Possesso e progressione',[
 ('touches','Tocchi','','sum'),('ballRecovery','Palloni recuperati','','sum'),('possessionLostCtrl','Possessi persi','','sum'),
 ('dispossessed','Palloni sottratti dagli avversari','','sum'),('unsuccessfulTouch','Controlli sbagliati','','sum'),
 ('ballCarriesCount','Conduzioni palla al piede','','sum'),('totalBallCarriesDistance','Distanza palla al piede','m','sum'),
 ('progressiveBallCarriesCount','Conduzioni progressive','','sum'),('totalProgressiveBallCarriesDistance','Distanza nelle conduzioni progressive','m','sum'),
 ('totalProgression','Progressione totale palla al piede','m','sum'),('bestBallCarryProgression','Migliore conduzione progressiva','m','max')]),
 ('Gioco aereo e difesa',[
 ('duelWon','Duelli complessivi vinti','','sum'),('duelLost','Duelli complessivi persi','','sum'),
 ('aerialWon','Duelli aerei vinti','','sum'),('aerialLost','Duelli aerei persi','','sum'),
 ('totalClearance','Spazzate e respinte','','sum'),('lastManTackle','Contrasti da ultimo uomo','','sum')]),
 ('Portiere',[
 ('goalsPrevented','Gol evitati rispetto alle attese','','sum'),
 ('penaltySave','Rigori parati','','sum'),('penaltyFaced','Rigori affrontati','','sum'),('savedShotsFromInsideTheBox','Parate su tiri in area','','sum'),
 ('totalKeeperSweeper','Uscite da libero tentate','','sum'),('accurateKeeperSweeper','Uscite da libero riuscite','','sum'),
 ('goodHighClaim','Prese alte','','sum'),('punches','Interventi di pugno','','sum')]),
 ('Prestazione fisica',[
 ('kilometersCovered','Distanza percorsa','km','sum'),('topSpeed','Velocità massima','km/h','max'),
 ('numberOfSprints','Sprint','','sum'),('metersCoveredRunningKm','Distanza in corsa','km','sum'),
 ('metersCoveredHighSpeedRunningKm','Distanza ad alta intensità','km','sum'),('metersCoveredSprintingKm','Distanza in sprint','km','sum')])]
DEFINITIONS={key:(label,unit,mode) for _,items in GROUPS for key,label,unit,mode in items}
KEEPER_KEYS={key for title,items in GROUPS if title=='Portiere' for key,*_ in items}


def clean_metrics(stats,position):
    result={}
    for key in DEFINITIONS:
        value=stats.get(key)
        if key in KEEPER_KEYS and position!='G':continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):continue
        if key!='goalsPrevented' and value<0:continue
        if key in {'penaltySave','penaltyFaced'} and (value>30 or int(value)!=value):continue
        # Exclude corrupted values while keeping signed goals prevented.
        limit=100000 if 'Distance' in key else 10000
        if abs(value)>limit:continue
        result[key]=value
    return result


def extract_players(lineups):
    players=[]
    for side in ('home','away'):
        for member in (lineups.get(side) or {}).get('players') or []:
            player=member.get('player') or {};stats=member.get('statistics') or {}
            minutes=stats.get('minutesPlayed');pid=player.get('id');position=member.get('position') or player.get('position')
            if isinstance(pid,bool) or not isinstance(pid,int) or isinstance(minutes,bool) or not isinstance(minutes,(int,float)) or not 0<minutes<=120:continue
            metrics=clean_metrics(stats,position)
            if metrics:players.append({'source_player_id':pid,'player_name':player.get('name') or 'Giocatore','side':side,'position':position,'minutes':int(minutes),'metrics':metrics})
    return players


class SofascoreAdvancedService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    @staticmethod
    def persist_fixture(c,season,fixture,players,fixture_links,player_links):
        from app.services.vt90_draft_store import Vt90DraftStore
        if not fixture.get('advanced_players'):return 0
        start=c.execute(text('SELECT start_date FROM sofascore_advanced_policy WHERE id=TRUE')).scalar()
        if start is None or date.fromisoformat(fixture['date'])<start:return 0
        count=0
        for item in fixture.get('advanced_players') or []:
            metrics=clean_metrics(item.get('metrics') or {},item.get('position'))
            if not metrics:continue
            fact={'source_player_id':item['source_player_id'],'player_name':item['player_name'],'team':item['team']}
            match,player,mapping=Vt90DraftStore.resolve(fixture,fact,players,fixture_links,player_links)
            c.execute(text("""INSERT INTO sofascore_player_advanced(season,source_event_id,source_player_id,source_player_name,source_team,source_date,source_position,minutes,match_id,player_id,mapping_status,metrics)
                VALUES(:season,:event,:source,:name,:team,CAST(:date AS DATE),:position,:minutes,:match,:player,:mapping,CAST(:metrics AS JSONB))
                ON CONFLICT(season,source_event_id,source_player_id) DO UPDATE SET source_player_name=EXCLUDED.source_player_name,source_team=EXCLUDED.source_team,
                source_date=EXCLUDED.source_date,source_position=EXCLUDED.source_position,minutes=EXCLUDED.minutes,match_id=EXCLUDED.match_id,player_id=EXCLUDED.player_id,
                mapping_status=EXCLUDED.mapping_status,metrics=EXCLUDED.metrics,fetched_at=CURRENT_TIMESTAMP"""),
                {'season':season,'event':fixture['event_id'],'source':item['source_player_id'],'name':item['player_name'],'team':item['team'],'date':fixture['date'],
                 'position':item['position'],'minutes':item['minutes'],'match':match,'player':player,'mapping':mapping,'metrics':json.dumps(metrics)})
            count+=1
        return count

    @staticmethod
    def reconcile(c,season,players,fixture_links,player_links,source_player_id=None):
        from app.services.vt90_draft_store import Vt90DraftStore
        rows=c.execute(text("SELECT * FROM sofascore_player_advanced WHERE season=:season AND player_id IS NULL AND (:source IS NULL OR source_player_id=:source)"),{'season':season,'source':source_player_id}).mappings().all()
        for row in rows:
            fixture=c.execute(text('SELECT facts FROM vt90_review_fixture_cache WHERE source_event_id=:id'),{'id':row['source_event_id']}).scalar()
            if not fixture:continue
            fact={'source_player_id':row['source_player_id'],'player_name':row['source_player_name'],'team':row['source_team']}
            match,player,mapping=Vt90DraftStore.resolve(fixture,fact,players,fixture_links,player_links)
            if match and player:c.execute(text("UPDATE sofascore_player_advanced SET match_id=:match,player_id=:player,mapping_status=:mapping WHERE season=:season AND source_event_id=:event AND source_player_id=:source AND player_id IS NULL"),{'match':match,'player':player,'mapping':mapping,'season':season,'event':row['source_event_id'],'source':row['source_player_id']})

    def records(self,season,player_ids,match_id=None,team=None,competition=None,friendlies_only=False):
        football_season_date_range(season)
        if not player_ids or friendlies_only:return []
        if competition and not competition.casefold().startswith('serie a'):return []
        with self.engine.connect() as c:
            rows=[dict(r) for r in c.execute(text("""SELECT s.*,m.home_team,m.away_team,m.competition FROM sofascore_player_advanced s
                JOIN matches m ON m.id=s.match_id JOIN sofascore_advanced_policy policy ON TRUE
                WHERE s.season=:season AND s.player_id=ANY(:players) AND s.source_date>=policy.start_date
                AND m.competition ILIKE 'serie a%'
                AND (:match IS NULL OR s.match_id=:match) AND s.metrics<>'{}'::jsonb
                ORDER BY s.source_date DESC,s.source_event_id,s.source_player_id"""),{'season':season,'players':list(player_ids),'match':match_id}).mappings()]
        if team:rows=[r for r in rows if same_team(r['source_team'],team)]
        grouped={}
        for row in rows:grouped.setdefault((row['player_id'],row['match_id']),[]).append(row)
        unique=[]
        for items in grouped.values():
            confirmed=[r for r in items if r['mapping_status']=='confirmed_identity']
            if len(items)==1:unique.append(items[0])
            elif len(confirmed)==1:unique.append(confirmed[0])
        return unique

    @staticmethod
    def summarize(rows):
        if not rows:return None
        groups=[]
        for title,definitions in GROUPS:
            items=[]
            for key,label,unit,mode in definitions:
                values=[r['metrics'][key] for r in rows if key in r['metrics']]
                if not values:continue
                value=max(values) if mode=='max' else sum(values)
                items.append({'key':key,'label':label,'value':round(value,3),'unit':unit,'samples':len(values),'aggregation':mode})
            ratios={'Creazione e distribuzione':[('accurateCross','totalCross','Precisione cross'),('accurateLongBalls','totalLongBalls','Precisione lanci lunghi')],
                    'Portiere':[('accurateKeeperSweeper','totalKeeperSweeper','Uscite da libero riuscite')]}
            for numerator,denominator,label in ratios.get(title,[]):
                pairs=[(r['metrics'][numerator],r['metrics'][denominator]) for r in rows if numerator in r['metrics'] and denominator in r['metrics'] and 0<=r['metrics'][numerator]<=r['metrics'][denominator]]
                total=sum(pair[1] for pair in pairs)
                if total>0:items.append({'key':numerator+'_percentage','label':label,'value':round(100*sum(pair[0] for pair in pairs)/total,2),'unit':'%','samples':len(pairs),'aggregation':'ratio'})
            if items:groups.append({'title':title,'items':items})
        if not groups:return None
        return {'source':'SofaScore','matches':len(rows),'groups':groups,'scope':'match' if len(rows)==1 else 'aggregate',
            'first_date':min(r['source_date'] for r in rows),'last_date':max(r['source_date'] for r in rows),
            'fetched_at':max(r['fetched_at'] for r in rows)}

    def availability(self,season,player_ids,team=None,competition=None,friendlies_only=False):
        try:rows=self.records(season,player_ids,team=team,competition=competition,friendlies_only=friendlies_only)
        except SQLAlchemyError:return {'matches':[],'players':{}}
        counts={}
        for row in rows:counts[str(row['player_id'])]=counts.get(str(row['player_id']),0)+1
        return {'matches':[f"{r['player_id']}:{r['match_id']}" for r in rows],'players':counts}

    def detail(self,season,player_id,match_id=None,team=None,competition=None,friendlies_only=False):
        rows=self.records(season,[player_id],match_id,team,competition,friendlies_only)
        summary=self.summarize(rows)
        if summary is None:raise ValueError('Statistiche avanzate non disponibili per questa selezione.')
        summary['scope']='match' if match_id else 'aggregate'
        return summary

    def enrich_profile(self,season,player_id,matches,datasets):
        try:rows=self.records(season,[player_id]) if player_id else []
        except SQLAlchemyError:return
        by_match={row['match_id']:row for row in rows}
        for match in matches:
            if match.get('source')=='api_football' and match.get('match_id') in by_match:
                match['advanced_statistics']=self.summarize([by_match[match['match_id']]])
        for dataset in datasets:
            if dataset['kind']!='player_season' or dataset.get('league_id')!=135:continue
            statistics=(dataset.get('payload') or {}).get('statistics') or {}
            if not isinstance(statistics,dict):continue
            team=(statistics.get('team') or {}).get('name')
            selected=[r for r in rows if team and same_team(r['source_team'],team)]
            if selected:
                dataset['payload']['advanced_statistics']=self.summarize(selected)
                dataset['payload']['advanced_statistics']['scope']='aggregate'
