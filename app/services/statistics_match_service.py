"""Local calendar for one team or the league, deduplicated before paging."""
from datetime import datetime,date,timezone
import re,unicodedata
from zoneinfo import ZoneInfo
from sqlalchemy import func,or_
from app.database.connection import SessionLocal
from app.database.models import Match,MatchExternalIdentity,Appearance,AppearanceAdvancedStat
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.normalization.team_names import canonical_team_name,same_team
from app.normalization.season import parse_diretta_date
from app.services.team_match_service import TeamMatchService


def competition_key(value):
    value = unicodedata.normalize("NFKC",str(value or "")).casefold().replace("-"," ")
    value = re.sub(r"\s*\(italia\)\s*$","",value)
    return " ".join(value.split())


def fixture_key(row):
    day = parse_diretta_date(str(row.get("date") or ""))
    return (canonical_team_name(row["home_team"]).casefold(),canonical_team_name(row["away_team"]).casefold(),
            str(day or row.get("date") or ""),competition_key(row.get("competition")),
            row.get("season"))


def deduplicate_fixtures(rows):
    parents={}
    def root(key):
        parents.setdefault(key,key)
        while parents[key]!=key:
            parents[key]=parents[parents[key]];key=parents[key]
        return key
    for row in rows:
        key=('calendar',*fixture_key(row));identity=row.get('api_fixture_id')
        if identity is not None:
            first,second=root(key),root(('api',str(identity),*fixture_key(row)[:2],*fixture_key(row)[3:]))
            parents[second]=first
    selected={}
    for row in rows:
        key=root(('calendar',*fixture_key(row)))
        current=selected.get(key)
        quality=lambda r:(r.get('status')=='completed',r.get('source')=='api_football',
            r.get('players_with_advanced_stats',0),r.get('players',0),bool(r.get('kickoff_at')),-r['match_id'])
        if current is None or quality(row)>quality(current):selected[key]=row
    return list(selected.values())



class StatisticsMatchService:
    def rows(self,season,team=None,scope='club',competition=None,friendlies_only=False,official_only=False,
             from_date=None,to_date=None,upcoming=False):
        teams=ApiFootballTeamResolver().league('Serie-A',season=season) if not team else []
        league_names={canonical_team_name(t.name).casefold() for t in teams}
        with SessionLocal() as db:
            query=db.query(Match).filter(Match.football_season==season,Match.status.in_(['scheduled','completed']))
            if scope!='all':query=query.filter(Match.competition_scope==scope)
            if competition:query=query.filter(Match.competition.ilike(f'%{competition}%'))
            if friendlies_only:query=query.filter(Match.is_friendly.is_(True))
            if official_only:query=query.filter(Match.is_friendly.is_(False))
            candidates=query.all()
            matches=[m for m in candidates if same_team(m.home_team,team) or same_team(m.away_team,team)] if team else [
                m for m in candidates if league_names.intersection({canonical_team_name(m.home_team).casefold(),
                    canonical_team_name(m.away_team).casefold()})]
            ids=[m.id for m in matches]
            links=dict(db.query(MatchExternalIdentity.match_id,MatchExternalIdentity.external_id).filter(
                MatchExternalIdentity.source=='api_football',MatchExternalIdentity.match_id.in_(ids)).all())
            played={};advanced={}
            if not upcoming:
                played=dict(db.query(Appearance.match_id,func.count(func.distinct(Appearance.player_id))).filter(
                    Appearance.match_id.in_(ids),Appearance.source!='sofascore',Appearance.played.is_(True),
                    or_(Appearance.minutes.is_(None),Appearance.minutes>0,Appearance.starter.is_(True)))
                    .group_by(Appearance.match_id).all())
                advanced=dict(db.query(Appearance.match_id,func.count(func.distinct(AppearanceAdvancedStat.appearance_id))).join(
                    Appearance,Appearance.id==AppearanceAdvancedStat.appearance_id).filter(
                    Appearance.match_id.in_(ids),Appearance.source!='sofascore',AppearanceAdvancedStat.source!='sofascore')
                    .group_by(Appearance.match_id).all())
            rows=[{**TeamMatchService._match(m),'status':m.status,'is_friendly':bool(m.is_friendly),
                'api_fixture_id':links.get(m.id) or (m.external_id if m.external_source=='api_football' else None),
                'players':played.get(m.id,0),'players_with_advanced_stats':advanced.get(m.id,0)} for m in matches]
        # Retired provider fixtures without an active API identity can have obsolete dates.
        rows=[row for row in rows if row['source']!='sofascore' or row['api_fixture_id']]
        rows=deduplicate_fixtures(rows)
        today=datetime.now(ZoneInfo('Europe/Rome')).date()
        start=date.fromisoformat(from_date) if from_date else None;end=date.fromisoformat(to_date) if to_date else None
        output=[]
        for row in rows:
            day=parse_diretta_date(row.get('date'))
            if upcoming:
                if row['status']!='scheduled' or day is None or day<today:continue
            elif row['status']!='completed':continue
            if start and (day is None or day<start):continue
            if end and (day is None or day>end):continue
            output.append(row)
        return sorted(output,key=lambda r:(parse_diretta_date(r.get('date')) or date.min,r.get('kickoff_at') or '',r['match_id']),reverse=not upcoming)
