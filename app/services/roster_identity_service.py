"""Read-only canonical roster membership shared by club and statistics views."""
from collections import defaultdict
from html import unescape
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.team_names import same_team


def name_key(value):
    from app.normalization.player_names import name_tokens
    return tuple(sorted(name_tokens(value)))


class RosterIdentityService:
    def __init__(self,engine=None):
        self.engine=engine or default_engine

    def load(self,season):
        # JSONB archives belong to the PostgreSQL store; lightweight SQLite
        # readers have no provider roster/rating archive to reconcile.
        if getattr(getattr(self.engine,'dialect',None),'name','postgresql') != 'postgresql':return []
        with self.engine.connect() as c:
            squads=c.execute(text("SELECT payload,imported_at FROM api_football_datasets WHERE kind='squad' AND season=:season AND league_id=135 ORDER BY imported_at DESC,id DESC"),{'season':season}).mappings().all()
            identities={int(e):pid for e,pid in c.execute(text("SELECT external_id,player_id FROM player_external_identities WHERE source='api_football' AND external_id ~ '^[0-9]+$'"))}
            aliases=dict(c.execute(text('SELECT source_player_id,target_player_id FROM player_merges')).all())
            players={r.id:dict(r._mapping) for r in c.execute(text('SELECT id,name,position,team_id FROM players'))}
            from app.services.player_name_service import PlayerNameService
            display_names=PlayerNameService.load(c,{pid:p['name'] for pid,p in players.items()})
            for pid,name in display_names.items():players[pid]['name']=name
        def canonical(pid):
            seen=set()
            while pid in aliases and pid not in seen:
                seen.add(pid);pid=aliases[pid]
            return pid
        result=[]
        for row in squads:
            p=row['payload'];members={};lookup=defaultdict(set)
            for player in p.get('players',[]):
                pid=canonical(identities.get(player['id']))
                if pid is None:continue
                local=players.get(pid,{})
                item={**player,'player_id':pid,'api_player_id':player['id'],'name':local.get('name') or unescape(player['name']),
                    'position':local.get('position') or {'Goalkeeper':'goalkeeper','Defender':'defender','Midfielder':'midfielder','Attacker':'forward'}.get(player.get('position'))}
                members[pid]=item
                for name in [player['name'],item['name']]:lookup[name_key(name)].add(pid)
            for pid,local in players.items():
                target=canonical(pid)
                if target in members:lookup[name_key(local['name'])].add(target)
            result.append({'team':p['team'],'members':members,'aliases':aliases,'names':dict(lookup),'updated_at':row['imported_at']})
        return result

    @staticmethod
    def team(rosters,team_name):
        return next((r for r in rosters if same_team(r['team']['name'],team_name)),None)

    @staticmethod
    def resolve(roster,pid=None,name=None):
        if roster is None:return pid
        seen=set()
        while pid in roster['aliases'] and pid not in seen:
            seen.add(pid);pid=roster['aliases'][pid]
        if pid is not None:
            return pid if pid in roster['members'] else None
        matches=roster['names'].get(name_key(name),set())
        return next(iter(matches)) if len(matches)==1 else None

    @classmethod
    def normalize(cls,rows,roster):
        if roster is None:return rows
        result=[]
        for row in rows:
            pid=cls.resolve(roster,row.get('player_id') or row.get('id'),row.get('player') or row.get('name'))
            if pid is None:continue
            member=roster['members'][pid]
            result.append({**row,'player_id':pid,'player':member['name'],'position':member['position'],'team':roster['team']['name'],'player_status':'ACTIVE'})
        return result
