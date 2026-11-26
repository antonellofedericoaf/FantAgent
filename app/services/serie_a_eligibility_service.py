"""Current-season eligibility is evidence, separate from historical player records."""
import json
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from sqlalchemy import text
from app.database.connection import engine
from app.normalization.team_names import canonical_team_name


class SerieAEligibilityService:
    @staticmethod
    def reconcile(season):
        with engine.begin() as c:
            snapshots=c.execute(text("""SELECT d.payload,r.fetched_at,d.request_key FROM api_football_datasets d
                JOIN api_football_responses r USING(request_key) WHERE d.kind='squad' AND d.season=:season
                AND d.league_id=135 AND r.status='complete'"""),{'season':season}).mappings().all()
            from app.normalization.season import football_season_from_date
            if season!=football_season_from_date(datetime.now(timezone.utc).date()):
                raise ValueError('La verifica delle rose correnti non si applica allo storico.')
            if len({r['payload']['team']['id'] for r in snapshots})!=20 or any(not r['payload'].get('players') for r in snapshots):
                raise ValueError('Servono tutte le venti rose complete per confermare le esclusioni.')
            if min(r['fetched_at'] for r in snapshots)<datetime.now(timezone.utc)-timedelta(hours=24):
                raise ValueError('Aggiorna le rose del provider prima di confermare nuove esclusioni.')
            teams={canonical_team_name(r.name):r.id for r in c.execute(text('SELECT id,name FROM teams'))}
            members=defaultdict(set)
            for row in snapshots:
                team=teams.get(canonical_team_name(row['payload']['team']['name']))
                if not team:raise ValueError('Una squadra del provider non è stata riconciliata.')
                for player in row['payload']['players']:members[str(player['id'])].add(team)
            players=c.execute(text("""SELECT p.id,p.team_id,x.external_id FROM players p
                LEFT JOIN player_external_identities x ON x.player_id=p.id AND x.source='api_football'
                WHERE p.status IS DISTINCT FROM 'MERGED'""")).mappings().all()
            existing={r["player_id"]:dict(r) for r in c.execute(text("SELECT player_id,eligible,team_id,evidence FROM player_serie_a_status WHERE season=:season"),{"season":season}).mappings()}
            counts=defaultdict(int)
            for row in players:
                found=members.get(row['external_id'],set())
                eligible=True if len(found)==1 else False if row['external_id'] and not found else None
                reason='Rosa Serie A attuale verificata' if eligible else 'Non presente nelle rose Serie A verificate' if eligible is False else 'Identità o squadra da verificare'
                team=next(iter(found)) if eligible else row['team_id']
                evidence={'source':'api_football','api_player_id':row['external_id'],'snapshot_at':max(r['fetched_at'] for r in snapshots).isoformat()}
                previous=existing.get(row['id'])
                counts[str(eligible)]+=1
                if previous and previous['eligible']==eligible and previous['team_id']==team and previous['evidence']==evidence:continue
                c.execute(text("""INSERT INTO player_serie_a_status(player_id,season,eligible,reason,team_id,evidence)
                    VALUES(:id,:season,:eligible,:reason,:team,CAST(:evidence AS JSONB))
                    ON CONFLICT(player_id,season) DO UPDATE SET eligible=EXCLUDED.eligible,reason=EXCLUDED.reason,
                    team_id=EXCLUDED.team_id,checked_at=NOW(),evidence=EXCLUDED.evidence
                    WHERE (player_serie_a_status.eligible,player_serie_a_status.team_id,player_serie_a_status.evidence)
                    IS DISTINCT FROM (EXCLUDED.eligible,EXCLUDED.team_id,EXCLUDED.evidence)"""),
                    {'id':row['id'],'season':season,'eligible':eligible,'reason':reason,'team':team,
                     'evidence':json.dumps(evidence)})
        return dict(counts)

    @staticmethod
    def statuses(season):
        with engine.connect() as c:
            return {r['player_id']:dict(r) for r in c.execute(text('SELECT player_id,eligible,reason,team_id FROM player_serie_a_status WHERE season=:season'),{'season':season}).mappings()}
