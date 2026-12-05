
"""Both approved claims and commissioner email invitations use one ownership boundary."""
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi import HTTPException
from managed_league_test_support import *
from app.services.league_team_assignment_service import LeagueTeamAssignmentService as Assignments
from app.services.managed_league_market import ManagedLeagueMarket as Market
from app.services.managed_league_models import Trade

class TeamAssignmentTests(ManagedLeagueDatabaseCase):
    def setUp(self):
        super().setUp()
        with self.engine.begin() as c:
            run(c,"UPDATE saas_users SET email_verified_at=now(),email=id::text||'@example.invalid'")
        self.league()

    def invite(self,tid=None,email="503@example.invalid",revision=0):
        with patch.dict(os.environ,{"SMTP_HOST":""}):
            return Assignments.invite(self.lid,self.sid,tid or self.teams[0]["id"],self.owner,email,revision,"http://testserver")

    def snapshot(self,tid):
        with self.engine.connect() as c:
            team=one(c,"SELECT * FROM league_teams WHERE id=:t",t=tid)
            roster=rows(c,"SELECT player_id,role,purchase_price FROM league_rosters WHERE team_id=:t AND released_at IS NULL ORDER BY player_id",t=tid)
        return team,roster

    def test_invite_does_not_assign_until_verified_recipient_accepts(self):
        item=self.invite()
        self.assertEqual(item["delivery_status"],"not_configured")
        self.assertIsNone(self.snapshot(self.teams[0]["id"])[0]["user_id"])
        self.assertEqual(len(Assignments.inbox(self.other)),1)
        preview=Assignments.preview(self.other,item["token"])
        self.assertEqual(preview["team_name"],self.teams[0]["team_name"])
        accepted=Assignments.respond(self.other,item["id"],True)
        self.assertTrue(accepted["accepted"])
        self.assertEqual(self.snapshot(self.teams[0]["id"])[0]["user_id"],503)
        self.assertTrue(Assignments.respond(self.other,item["id"],True)["unchanged"])
        self.assertEqual(Leagues.view(self.lid,self.sid,self.other)["user_id"],503)

    def test_mismatched_account_tampered_link_and_unverified_email_blocked(self):
        item=self.invite()
        with self.assertRaises(HTTPException):Assignments.preview(self.outsider,item["token"])
        with self.assertRaises(HTTPException):Assignments.respond(self.outsider,item["id"],True)
        with self.assertRaises(HTTPException):Assignments.preview(self.other,item["token"][:-1]+("1" if item["token"][-1]!="1" else "0"))
        with self.engine.begin() as c:run(c,"UPDATE saas_users SET email_verified_at=NULL WHERE id=503")
        with self.assertRaises(HTTPException) as error:Assignments.respond(self.other,item["id"],True)
        self.assertEqual(error.exception.status_code,403)
        self.assertIsNone(self.snapshot(self.teams[0]["id"])[0]["user_id"])

    def test_reassign_preserves_roster_credits_and_lineups(self):
        self.assign();self.calendar()
        tid=self.teams[0]["id"]
        Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup())
        before,roster=self.snapshot(tid)
        item=self.invite(tid,"505@example.invalid",before["assignment_revision"])
        self.assertEqual(self.snapshot(tid)[0]["user_id"],501)
        Assignments.respond(self.outsider,item["id"],True)
        after,current=self.snapshot(tid)
        self.assertEqual(after["user_id"],505);self.assertEqual(after["credits"],before["credits"]);self.assertEqual(current,roster)
        with self.engine.connect() as c:self.assertIsNotNone(one(c,"SELECT id FROM league_lineups WHERE team_id=:t",t=tid))
        with self.assertRaises(HTTPException):
            Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup())
        Lineups.save(self.lid,self.sid,self.rid,tid,self.outsider,self.lineup().model_copy(update={"revision":1}))

    def test_remove_allows_new_assignment_and_preserves_25(self):
        self.assign();tid=self.teams[0]["id"];before,roster=self.snapshot(tid)
        Assignments.remove(self.lid,self.sid,tid,self.owner,before["assignment_revision"],501,"Errore nel collaudo")
        after,current=self.snapshot(tid)
        self.assertIsNone(after["user_id"]);self.assertEqual(roster,current);self.assertEqual(after["credits"],before["credits"])
        item=self.invite(tid,"505@example.invalid",after["assignment_revision"])
        Assignments.respond(self.outsider,item["id"],True)
        self.assertEqual(self.snapshot(tid)[0]["user_id"],505)

    def test_member_cannot_remove_or_invite_and_stale_changes_fail(self):
        self.assign();tid=self.teams[0]["id"];team,_=self.snapshot(tid)
        with self.assertRaises(HTTPException):Assignments.remove(self.lid,self.sid,tid,self.other,team["assignment_revision"],501,"Tentativo non autorizzato")
        with self.assertRaises(HTTPException):Assignments.invite(self.lid,self.sid,tid,self.other,"505@example.invalid",team["assignment_revision"],"http://testserver")
        with self.assertRaises(HTTPException):Assignments.remove(self.lid,self.sid,tid,self.owner,999,501,"Pannello non aggiornato")
        with self.assertRaises(HTTPException):Assignments.remove(self.lid,self.sid,tid,self.owner,team["assignment_revision"],503,"Gestore non corrispondente")

    def test_invite_expiry_revoke_and_resend(self):
        old=self.invite();new=self.invite()
        with self.assertRaises(HTTPException):Assignments.respond(self.other,old["id"],True)
        Assignments.revoke(self.lid,self.sid,new["id"],self.owner)
        with self.assertRaises(HTTPException):Assignments.respond(self.other,new["id"],True)
        expired=self.invite()
        with self.engine.begin() as c:run(c,"UPDATE league_team_invitations SET expires_at=now()-interval '1 minute' WHERE id=:i",i=expired["id"])
        with self.assertRaises(HTTPException):Assignments.respond(self.other,expired["id"],True)

    def test_future_account_can_accept_after_registering(self):
        item=self.invite(email="new.participant@example.invalid")
        with self.engine.begin() as c:
            run(c,"UPDATE saas_users SET email='new.participant@example.invalid' WHERE id=505")
        self.assertEqual(len(Assignments.inbox(self.outsider)),1)
        Assignments.respond(self.outsider,item["id"],True)
        self.assertEqual(self.snapshot(self.teams[0]["id"])[0]["user_id"],505)

    def test_pending_trades_cancel_on_removal(self):
        self.assign()
        proposal=Trade(receiver_team_id=self.teams[1]["id"],offered_player_ids=[self.candidates[3]["player_id"]],
            requested_player_ids=[self.candidates[28]["player_id"]])
        # A pending trade created before the exclusive market was retired.
        item={"trade_id":secrets.token_hex(12)}
        with self.engine.begin() as c:
            run(c,"""INSERT INTO league_trades(id,season_id,proposer_team_id,receiver_team_id,offered_player_ids,requested_player_ids)
                VALUES(:i,:s,:p,:r,CAST(:a AS jsonb),CAST(:b AS jsonb))""",
                i=item["trade_id"],s=self.sid,p=self.teams[0]["id"],r=self.teams[1]["id"],
                a=dump(proposal.offered_player_ids),b=dump(proposal.requested_player_ids))
        team,_=self.snapshot(self.teams[0]["id"])
        Assignments.remove(self.lid,self.sid,team["id"],self.owner,team["assignment_revision"],501,"Cambio gestore squadra")
        with self.engine.connect() as c:self.assertEqual(one(c,"SELECT status FROM league_trades WHERE id=:i",i=item["trade_id"])["status"],"CANCELLED")

    def test_claim_approval_revokes_competing_email_invite(self):
        item=self.invite()
        claim=Leagues.claim(self.lid,self.sid,self.owner,self.teams[0]["id"])
        Leagues.resolve_claim(self.lid,self.sid,self.owner,claim["request_id"],True)
        with self.assertRaises(HTTPException):Assignments.respond(self.other,item["id"],True)

    def test_delivery_success_failure_and_no_unconfigured_log(self):
        with patch.dict(os.environ,{"SMTP_HOST":"smtp.invalid"}),patch("app.services.email_service.EmailService.send",return_value={"sent":True}) as sender:
            sent=Assignments.invite(self.lid,self.sid,self.teams[0]["id"],self.owner,"503@example.invalid",0,"http://testserver")
            self.assertEqual(sent["delivery_status"],"smtp");self.assertEqual(sender.call_count,1)
            self.assertIn("#team-invite=",sender.call_args.args[2])
        with patch.dict(os.environ,{"SMTP_HOST":"smtp.invalid"}),patch("app.services.email_service.EmailService.send",side_effect=OSError("test")):
            failed=Assignments.invite(self.lid,self.sid,self.teams[0]["id"],self.owner,"503@example.invalid",0,"http://testserver")
            self.assertEqual(failed["delivery_status"],"failed")
        with patch.dict(os.environ,{"SMTP_HOST":""}),patch("app.services.email_service.EmailService.send") as sender:
            self.invite();sender.assert_not_called()

    def test_concurrent_invitations_cannot_assign_two_teams_to_same_user(self):
        first=self.invite(self.teams[0]["id"])
        second=self.invite(self.teams[1]["id"])
        def accept(invitation):
            try:return Assignments.respond(self.other,invitation["id"],True)
            except HTTPException as error:return error.status_code
        with ThreadPoolExecutor(2) as pool:
            outcomes=list(pool.map(accept,[first,second]))
        self.assertEqual(sum(isinstance(x,dict) for x in outcomes),1)
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM league_teams WHERE season_id=:s AND user_id=503",s=self.sid).scalar(),1)

    def test_http_permissions_and_two_flows(self):
        base=f"/api/leagues/{self.lid}/seasons/{self.sid}"
        result=self.client.post(base+"/teams/"+self.teams[0]["id"]+"/invitations",json={"email":"503@example.invalid","revision":0})
        self.assertEqual(result.status_code,200,result.text)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(503))
        inbox=self.client.get("/api/leagues").json()["invitations"]
        self.assertEqual(len(inbox),1)
        response=self.client.post("/api/leagues/team-invitations/"+inbox[0]["id"]+"/respond",json={"accept":True})
        self.assertEqual(response.status_code,200,response.text)
        response=self.client.post(base+"/teams/"+self.teams[0]["id"]+"/unassign",json={"revision":1,"expected_user_id":503})
        self.assertEqual(response.status_code,403)
