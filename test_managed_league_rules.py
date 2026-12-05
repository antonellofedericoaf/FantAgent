
"""Frozen rules, byes, missing lineups and Mantra exercise the same persistent flow."""
from unittest.mock import patch
from fastapi import HTTPException
from managed_league_test_support import *
from app.services.managed_league_results import calculate,standings
from app.services.managed_league_lineups import freeze_due,validate_lineup
from app.services.managed_league_insights import recommend

class LeagueRuleIntegrationTests(ManagedLeagueDatabaseCase):
    def test_rules_are_frozen_at_deadline(self):
        self.league();self.assign();self.calendar();self.due()
        changed=LeagueSettings(goal=5,home_advantage=2)
        Leagues.settings(self.lid,self.sid,self.owner,changed,1)
        with self.engine.connect() as c:
            r=one(c,"SELECT * FROM league_rounds WHERE id=:r",r=self.rid)
            s=one(c,"SELECT settings FROM league_seasons WHERE id=:s",s=self.sid)
        self.assertEqual(r["rules"]["goal"],3)
        self.assertEqual(s["settings"]["goal"],5)
        self.assertIsNotNone(r["locked_at"])

    def test_missing_lineup_zero_even_with_home_advantage(self):
        self.league(settings=LeagueSettings(home_advantage=2));self.assign();self.calendar()
        Lineups.save(self.lid,self.sid,self.rid,self.teams[1]["id"],self.other,self.lineup(1))
        self.due();self.publish_fake()
        with self.engine.begin() as c:
            calculate(c,self.lid,self.sid,self.rid,self.owner)
            result=one(c,"SELECT points,detail FROM league_results WHERE team_id=:t",t=self.teams[0]["id"])
        self.assertEqual(float(result["points"]),0)
        self.assertTrue(result["detail"]["missing_lineup"])

    def test_total_points_has_no_fake_win_points(self):
        self.league();self.assign();self.calendar("PUNTI_TOTALI")
        for i,user in [(0,self.owner),(1,self.other)]:
            Lineups.save(self.lid,self.sid,self.rid,self.teams[i]["id"],user,self.lineup(i))
        self.due();self.publish_fake()
        with self.engine.begin() as c:
            calculate(c,self.lid,self.sid,self.rid,self.owner)
            cp=one(c,"SELECT competition_id FROM league_rounds WHERE id=:r",r=self.rid)["competition_id"]
            table=standings(c,cp)
        self.assertTrue(all(t["total"]==66 and t["points"]==0 and t["played"]==1 for t in table))

    def test_odd_teams_bye_has_no_match_points(self):
        self.league(3);self.calendar()
        with self.engine.begin() as c:
            roster_ids=[p["player_id"] for p in self.candidates[:75]]
            for ti,team in enumerate(self.teams):
                payload=self.lineup(ti)
                run(c,"""INSERT INTO league_lineups(id,round_id,team_id,formation,starters,bench)
                    VALUES(:i,:r,:t,'3-4-3',CAST(:a AS jsonb),CAST(:b AS jsonb))""",
                    i=secrets.token_hex(12),r=self.rid,t=team["id"],a=dump(payload.starters),b=dump(payload.bench))
        self.due();self.publish_fake()
        with self.engine.begin() as c:
            calculate(c,self.lid,self.sid,self.rid,self.owner)
            cp=one(c,"SELECT competition_id FROM league_rounds WHERE id=:r",r=self.rid)["competition_id"]
            table=standings(c,cp)
        self.assertEqual(sum(t["played"] for t in table),2)
        self.assertEqual(sum(t["points"] for t in table),2)
        self.assertTrue(all(t["total"]==66 for t in table))

    def test_mantra_25_players_14_bench_and_recommendation(self):
        candidates=deepcopy_candidates(self.candidates)
        for p in candidates:
            p["mantra_roles"]={"P":["POR"],"D":["DC"],"C":["E","M","C"],"A":["W","A","PC"]}[p["classic_role"]]
        with patch("app.services.managed_league_service.catalogue",return_value=candidates):
            self.league(settings=LeagueSettings(game_mode="mantra",allowed_formations=["3-4-3"]))
        self.assign();self.calendar()
        with self.engine.connect() as c:
            roster=rows(c,"SELECT r.*,p.name FROM league_rosters r JOIN players p ON p.id=r.player_id WHERE r.team_id=:t AND r.released_at IS NULL",t=self.teams[0]["id"])
        enriched=[{**p,"recommendation_score":float(i),"probability":80} for i,p in enumerate(roster)]
        recommended=recommend(enriched,"3-4-3",LeagueSettings(game_mode="mantra",allowed_formations=["3-4-3"]).model_dump())
        payload=Lineup(formation="3-4-3",starters=recommended["starters"],bench=recommended["bench"])
        Lineups.save(self.lid,self.sid,self.rid,self.teams[0]["id"],self.owner,payload)
        self.due();self.publish_fake()
        with self.engine.begin() as c:
            calculate(c,self.lid,self.sid,self.rid,self.owner)
            result=one(c,"SELECT detail FROM league_results WHERE team_id=:t",t=self.teams[0]["id"])["detail"]
        self.assertEqual(len(result["players"]),11)
        self.assertEqual(len(result["lineup_review"]),25)

    def test_new_season_does_not_change_previous_rosters(self):
        self.league()
        new=Leagues.create_season(self.lid,self.owner,CreateLeague(name="Next",season="2027-2028",budget=500,max_teams=12))
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE season_id=:s",s=self.sid).scalar(),50)
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE season_id=:s",s=new["season_id"]).scalar(),0)
        self.assertEqual(len(Leagues.list(self.owner)),2)

def deepcopy_candidates(items):
    import copy
    return copy.deepcopy(items)
