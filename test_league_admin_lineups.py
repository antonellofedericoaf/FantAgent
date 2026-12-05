"""League commissioners can enter lineups; other managers remain isolated."""
from unittest.mock import patch
from fastapi import HTTPException
from managed_league_test_support import *

class AdminLineupTests(ManagedLeagueDatabaseCase):
    def setUp(self):
        super().setUp();self.league();self.calendar()

    def url(self,team_index=0):
        return f"/api/leagues/{self.lid}/seasons/{self.sid}/rounds/{self.rid}/teams/{self.teams[team_index]['id']}"

    def test_commissioner_without_own_team_submits_for_unassigned_teams_and_records_actor(self):
        for i in [0,1]:
            tid=self.teams[i]["id"]
            self.assertTrue(Lineups.view(self.lid,self.sid,self.rid,tid,self.owner)["admin_edit"])
            Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup(i))
        with self.engine.connect() as c:
            lineups=rows(c,"SELECT * FROM league_lineups ORDER BY team_id")
            history=rows(c,"SELECT * FROM league_lineup_history")
            self.assertEqual(len(lineups),2)
            self.assertTrue(all(l["submitted_by"]==501 for l in lineups))
            self.assertTrue(all(h["actor_id"]==501 and h["payload"]["admin_submission"] for h in history))
            self.assertEqual(run(c,"SELECT count(*) FROM league_market_logs WHERE action_type='FORMAZIONE_ADMIN'").scalar(),2)
            self.assertEqual(run(c,"SELECT count(*) FROM league_teams WHERE user_id IS NOT NULL").scalar(),0)

    def test_commissioner_and_site_admin_can_edit_other_team_but_premium_participant_cannot(self):
        self.assign();tid=self.teams[1]["id"]
        result=Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup(1))
        self.assertEqual(result["revision"],1)
        payload=self.lineup(1).model_copy(update={"revision":1})
        Lineups.save(self.lid,self.sid,self.rid,tid,self.admin,payload)
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,self.teams[0]["id"],self.other,self.lineup())
        with self.assertRaises(HTTPException):Lineups.view(self.lid,self.sid,self.rid,self.teams[0]["id"],self.other)
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,tid,self.outsider,self.lineup(1))

    def test_owner_can_edit_after_admin_with_current_revision(self):
        self.assign()
        Lineups.save(self.lid,self.sid,self.rid,self.teams[1]["id"],self.owner,self.lineup(1))
        view=Lineups.view(self.lid,self.sid,self.rid,self.teams[1]["id"],self.other)
        self.assertFalse(view["admin_edit"]);self.assertTrue(view["can_edit"])
        self.assertEqual(Lineups.save(self.lid,self.sid,self.rid,self.teams[1]["id"],self.other,self.lineup(1).model_copy(update={"revision":1}))["revision"],2)
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,self.teams[1]["id"],self.owner,self.lineup(1).model_copy(update={"revision":1}))

    def test_admin_still_obeys_deadline_roster_and_formation(self):
        tid=self.teams[1]["id"]
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup(0))
        bad=self.lineup(1).model_copy(update={"formation":"4-4-2"})
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,bad)
        self.due()
        for user in [self.owner,self.admin]:
            with self.assertRaises(HTTPException) as error:Lineups.save(self.lid,self.sid,self.rid,tid,user,self.lineup(1))
            self.assertEqual(error.exception.status_code,409)
        view=Lineups.view(self.lid,self.sid,self.rid,tid,self.owner)
        self.assertFalse(view["can_edit"])

    def test_http_guest_basic_premium_admin_suspended_and_origin(self):
        self.assign()
        # A Basic user administering this league can set the Premium participant's lineup.
        payload=self.lineup(1).model_dump()
        self.assertEqual(self.client.put(self.url(1)+"/lineup",json=payload).status_code,200)
        for uid,status in [(503,403),(505,404),(504,403)]:
            self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            self.assertEqual(self.client.put(self.url(0)+"/lineup",json=self.lineup(0).model_dump()).status_code,status)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(502))
        payload["revision"]=1
        self.assertEqual(self.client.put(self.url(1)+"/lineup",json=payload).status_code,200)
        self.assertEqual(self.client.put(self.url(1)+"/lineup",headers={"Origin":"https://evil.invalid"},json=payload).status_code,403)
        self.client.cookies.clear()
        self.assertEqual(self.client.put(self.url(1)+"/lineup",json=payload).status_code,401)

    def test_market_api_disabled_for_classic_and_mantra_exclusive_leagues(self):
        base=f"/api/leagues/{self.lid}/seasons/{self.sid}"
        for mode in ["classic","mantra"]:
            # This fixture switch tests the access gate independently of roster allocation.
            with self.engine.begin() as c:run(c,"UPDATE league_seasons SET settings=jsonb_set(settings,'{game_mode}',CAST(:m AS jsonb)) WHERE id=:s",m=dump(mode),s=self.sid)
            for path,method,payload in [
                ("/free-agents","GET",None),
                (f"/teams/{self.teams[0]['id']}/replace","POST",{"outgoing_id":1,"incoming_id":2,"quote_id":1,"request_key":"closed-market-request"}),
                (f"/teams/{self.teams[0]['id']}/trades","POST",{"receiver_team_id":self.teams[1]["id"],"offered_player_ids":[1],"requested_player_ids":[2]}),
                ("/trades/old-trade","POST",{"action":"accept"})]:
                response=self.client.request(method,base+path,json=payload)
                self.assertEqual(response.status_code,409,response.text)
                self.assertIn("solo nelle leghe a listone",response.text)
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT sum(credits) FROM league_teams").scalar(),196)
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE released_at IS NULL").scalar(),50)

if __name__=="__main__":unittest.main()
