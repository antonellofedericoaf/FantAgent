"""Keep sports ratings from different providers separate, matching canonical identities."""
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import canonical_team_name


class RatingComparisonService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    @staticmethod
    def key(pid,day,home,away):
        parsed=parse_diretta_date(str(day))
        return pid,str(parsed or str(day)[:10]),canonical_team_name(home),canonical_team_name(away)

    def load(self,season):
        if getattr(getattr(self.engine,'dialect',None),'name','postgresql') != 'postgresql':return {}
        with self.engine.connect() as c:
            aliases=dict(c.execute(text('SELECT source_player_id,target_player_id FROM player_merges')).all())
            rows=c.execute(text("""SELECT a.player_id,a.rating,m.date,m.home_team,m.away_team FROM appearances a
                JOIN matches m ON m.id=a.match_id WHERE a.source='diretta' AND a.rating IS NOT NULL AND (a.played IS TRUE OR a.minutes>0)
                AND m.football_season=:season ORDER BY a.id DESC"""),{'season':season}).mappings().all()
        result={}
        for row in rows:
            pid=row['player_id'];seen=set()
            while pid in aliases and pid not in seen:seen.add(pid);pid=aliases[pid]
            result.setdefault(self.key(pid,row['date'],row['home_team'],row['away_team']),row['rating'])
        return result
