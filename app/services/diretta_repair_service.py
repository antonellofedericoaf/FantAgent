"""Bounded Diretta vote repair. API evidence narrows requests only when complete."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
from time import perf_counter
from zoneinfo import ZoneInfo
from sqlalchemy import or_, text
from app.database.models import Appearance, Match, Player, PlayerExternalIdentity
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import canonical_team_name


@dataclass
class RepairPlan:
    fixtures: dict = field(default_factory=dict)
    participants: dict = field(default_factory=dict)
    hashes: dict = field(default_factory=dict)
    attempts: dict = field(default_factory=dict)
    deferred_history: int = 0
    deferred_cooldown: int = 0
    api_narrowed: int = 0
    from_date: str | None = None

    def targets_for(self, player):
        return {fid for fid in self.fixtures
                if self.participants.get(fid) is None
                or str(player.external_id) in self.participants[fid]}


class DirettaRepairService:
    RECENT_DAYS = 7

    def __init__(self, db, season, team_name, now=None):
        self.db, self.season = db, season
        self.team_key = canonical_team_name(team_name)
        self.now = now or datetime.now(timezone.utc)
        self.postgres = db.get_bind().dialect.name == "postgresql"

    def plan(self, result_ids, players, *, history=False, force=False, recent_days=7):
        started = perf_counter()
        result_ids = {str(fid) for fid in result_ids if fid}
        plan = RepairPlan()
        rows = self.db.query(Match).filter(
            Match.external_source == "diretta", Match.external_id.in_(result_ids),
            Match.status == "completed",
        ).all()
        found = {str(m.external_id):m for m in rows}
        checks = {}
        if self.postgres and result_ids:
            checks = {r["external_match_id"]:dict(r) for r in self.db.execute(text("""
                SELECT * FROM diretta_rating_checks
                WHERE season=:s AND team_key=:t AND external_match_id=ANY(:ids)"""),
                {"s":self.season,"t":self.team_key,"ids":list(result_ids)}).mappings()}
        today = self.now.astimezone(ZoneInfo('Europe/Rome')).date()
        floor = today - timedelta(days=recent_days)
        for fid in sorted(set(result_ids)):
            match = found.get(fid)
            day = parse_diretta_date(match.date) if match else None
            if match and match.football_season != self.season:
                continue
            if day and day < floor and not history:
                plan.deferred_history += 1
                continue
            if day and day > today:
                continue
            # A missing calendar link cannot justify narrowing the roster.
            plan.fixtures[fid] = match
        plan.participants = self._participants(plan.fixtures, players)
        roster = sorted(str(p.external_id) for p in players if p.external_source == "diretta")
        for fid, match in list(plan.fixtures.items()):
            selected = plan.participants.get(fid)
            payload = [fid, match.date if match else None,
                       [match.home_score,match.away_score] if match else None,
                       sorted(selected) if selected is not None else roster]
            fingerprint = hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            plan.hashes[fid] = fingerprint
            check = checks.get(fid)
            same = check and check["input_hash"] == fingerprint
            plan.attempts[fid] = check["attempts"] if same else 0
            next_at = check["next_check_at"] if same else None
            if next_at and next_at.tzinfo is None:
                next_at = next_at.replace(tzinfo=timezone.utc)
            if not force and next_at and next_at > self.now:
                plan.deferred_cooldown += 1
                del plan.fixtures[fid]
                continue
            plan.api_narrowed += selected is not None
        dates = [parse_diretta_date(m.date) for m in plan.fixtures.values() if m]
        dates = [d for d in dates if d]
        plan.from_date = (min(dates)-timedelta(days=3)).isoformat() if dates else floor.isoformat()
        self.plan_seconds = round(perf_counter()-started,3)
        return plan

    def _participants(self, fixtures, roster):
        fallback = dict.fromkeys(fixtures)
        if not fixtures or not self.postgres:
            return fallback
        # Resolve only explicit identities/merges; initials and fuzzy names never
        # exclude a profile from collection.
        merges = dict(self.db.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
        def canonical(pid):
            seen = set()
            while pid in merges and pid not in seen:
                seen.add(pid);pid=merges[pid]
            return pid
        identities = {}
        for pid, source, external in self.db.execute(text("""
            SELECT player_id,source,external_id FROM player_external_identities
            WHERE source IN ('diretta','api_football')
            UNION SELECT id,external_source,external_id FROM players
            WHERE external_source IN ('diretta','api_football')""")):
            identities.setdefault((source,str(external)),set()).add(canonical(pid))
        roster_by_person = {}
        for p in roster:
            if p.external_source != "diretta":
                continue
            ids = identities.get(("diretta",str(p.external_id)),set())
            if len(ids) == 1:
                roster_by_person.setdefault(next(iter(ids)),set()).add(str(p.external_id))
        lineups = self.db.execute(text("""SELECT l.match_id,l.team_name,l.raw_data,m.date,m.home_team,m.away_team,
            m.home_score,m.away_score FROM match_team_lineups l JOIN matches m ON m.id=l.match_id
            WHERE m.football_season=:s AND m.status='completed'
            AND l.source='api_football' AND l.confirmed IS TRUE"""),{"s":self.season}).mappings()
        candidates = {}
        for row in lineups:
            raw = row["raw_data"]
            if not isinstance(raw,dict):
                continue
            entries = raw.get("players") or []
            if not isinstance(entries,list) or any(not isinstance(e,dict) for e in entries):
                continue
            # The imported normalized lineup includes API player IDs and both
            # starters and bench; incomplete or duplicate identities fall back.
            starters = [e for e in entries if e.get("substitute") is False]
            if len(starters) != 11:
                continue
            day = parse_diretta_date(row["date"])
            pair = (canonical_team_name(row["home_team"]),canonical_team_name(row["away_team"]))
            for fid, match in fixtures.items():
                if not match or parse_diretta_date(match.date) != day:
                    continue
                if pair != (canonical_team_name(match.home_team),canonical_team_name(match.away_team)):
                    continue
                if any(a is not None and b is not None and a != b for a,b in (
                    (match.home_score,row["home_score"]),(match.away_score,row["away_score"]))):
                    continue
                # Only this team's confirmed lineup can narrow its roster.
                if canonical_team_name(row["team_name"]) != self.team_key:
                    continue
                candidates.setdefault(fid,[]).append(dict(row))
        for fid, values in candidates.items():
            if len(values) != 1:
                continue
            row = values[0]
            appearances = {canonical(pid):(played,minutes) for pid,played,minutes in self.db.query(
                Appearance.player_id,Appearance.played,Appearance.minutes
            ).filter(Appearance.match_id==row["match_id"],Appearance.source=="api_football").all()}
            expected=set();covered=True
            for entry in row["raw_data"]["players"]:
                raw_stats = entry.get("raw_api_football_statistics") or {}
                games = raw_stats.get("games") if isinstance(raw_stats,dict) else None
                if not isinstance(games,dict) or "minutes" not in games or not isinstance(games.get("substitute"),bool):
                    covered=False;break
                if entry.get("substitute") is False and games["minutes"] is None:
                    covered=False;break
                ext = str((entry.get("player") or {}).get("id"))
                ids = identities.get(("api_football",ext),set())
                if len(ids)!=1 or next(iter(ids)) not in appearances:
                    covered=False;break
                pid=next(iter(ids));played,minutes=appearances[pid]
                if played is None:
                    covered=False;break
                participant = played is True or (minutes or 0)>0 or entry.get("substitute") is False
                if participant:
                    matches=roster_by_person.get(pid,set())
                    if len(matches)!=1:
                        covered=False;break
                    expected.update(matches)
            if covered and len(expected)>=11:
                fallback[fid]=expected
        return fallback

    def finish(self, plan, players, successful, errors, rated_ids, *, limited=False):
        if not self.postgres:
            return
        for fid in plan.fixtures:
            expected={str(p.external_id) for p in players
                      if p.external_source=="diretta" and fid in plan.targets_for(p)}
            checked={external for external,ids in successful.items() if fid in ids}
            if fid in rated_ids:
                status="rated"
            elif limited or not expected or not expected <= checked or errors:
                status="error" if errors else "incomplete"
            else:
                # A successful but empty page is not proof that the provider
                # does not offer ratings. Require actual participation records.
                identity_ids=self.db.query(PlayerExternalIdentity.player_id).filter(
                    PlayerExternalIdentity.source=="diretta",PlayerExternalIdentity.external_id.in_(expected))
                legacy_ids=self.db.query(Player.id).filter(
                    Player.external_source=="diretta",Player.external_id.in_(expected))
                count=self.db.query(Appearance.player_id).join(Match,Appearance.match_id==Match.id).filter(
                    Match.external_source=="diretta",Match.external_id==fid,
                    Appearance.source=="diretta",
                    or_(Appearance.player_id.in_(identity_ids),Appearance.player_id.in_(legacy_ids)),
                    (Appearance.played.is_(True) | (Appearance.minutes>0)),
                ).distinct().count()
                status="unavailable" if count>=11 else "incomplete"
            attempts=plan.attempts[fid]+1
            if status=="rated":
                hours=24*7
            elif status in {"error","incomplete"}:
                hours=min(24,2**min(attempts-1,4))
            else:
                hours=[1,6,24,24*7][min(attempts-1,3)]
            self.db.execute(text("""INSERT INTO diretta_rating_checks(
                season,team_key,external_match_id,input_hash,status,attempts,checked_at,next_check_at,checked_players)
                VALUES(:s,:t,:f,:h,:status,:a,:now,:next,:n)
                ON CONFLICT(season,team_key,external_match_id) DO UPDATE SET
                input_hash=EXCLUDED.input_hash,status=EXCLUDED.status,attempts=EXCLUDED.attempts,
                checked_at=EXCLUDED.checked_at,next_check_at=EXCLUDED.next_check_at,
                checked_players=EXCLUDED.checked_players"""),
                {"s":self.season,"t":self.team_key,"f":fid,"h":plan.hashes[fid],"status":status,
                 "a":attempts,"now":self.now,"next":self.now+timedelta(hours=hours),"n":len(checked)})
        self.db.commit()
