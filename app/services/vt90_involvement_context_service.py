"""Match-specific role buckets for the frozen VT90 involvement references."""
from collections import defaultdict
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.analysis.vt90_involvement import ROLE_GROUPS
from app.services.recent_tactical_role_service import RecentTacticalRoleService


def fixture_role_groups(lineups):
    candidates=defaultdict(set)
    for line in lineups:
        formation=line.get('formation')
        roles=RecentTacticalRoleService.FORMATION_ROLES.get(formation)
        if not roles:
            continue
        members=[item for item in (line.get('raw_data') or {}).get('players',[]) if not item.get('substitute')]
        try:
            grid=sorted((tuple(map(int,item['player']['grid'].split(':'))),item['player']['id']) for item in members)
            expected=[(1,1)]+[(r+2,i+1) for r,n in enumerate(map(int,formation.split('-'))) for i in range(n)]
            if len(grid)!=11 or [g for g,p in grid]!=expected or len({pid for _,pid in grid})!=11:
                continue
            if any(not isinstance(pid,int) or isinstance(pid,bool) for _,pid in grid):
                continue
        except (KeyError,ValueError,TypeError):
            continue
        for (_,pid),role in zip(grid,roles):
            if isinstance(pid,int) and not isinstance(pid,bool) and role in ROLE_GROUPS:
                candidates[(line['match_id'],pid)].add(ROLE_GROUPS[role])
    return {key:next(iter(values)) for key,values in candidates.items() if len(values)==1}


class Vt90InvolvementContextService:
    def __init__(self,engine=None):
        self.engine=engine or default_engine

    def load(self,match_ids):
        if not match_ids:
            return {}
        with self.engine.connect() as c:
            lineups=[dict(row) for row in c.execute(text("""SELECT match_id,formation,raw_data
                FROM match_team_lineups WHERE match_id=ANY(:matches)
                AND source='api_football' AND confirmed=TRUE"""),{'matches':list(match_ids)}).mappings()]
        return fixture_role_groups(lineups)
