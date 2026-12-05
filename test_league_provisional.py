"""Post-match previews keep incomplete data distinct from S.V. and final results."""
from unittest.mock import patch,Mock
import pytest
from app.services.managed_league_models import LeagueSettings
from app.services.managed_league_provisional import enrich,partial,load_votes
from app.services.vt90_service import match_input
from app.services.sofascore_advanced_service import clean_metrics,extract_players
from managed_league_test_support import ManagedLeagueDatabaseCase,counters,Lineups,one

RULES=LeagueSettings().model_dump()

def rating(pid=1,**changes):
    return {"player_id":pid,"match_id":10,"vt90":7.3,"minutes":90,"inputs":counters(),**changes}

def test_keeper_save_survives_extraction_and_missing_api_counter():
    stats={"minutesPlayed":90,"penaltySave":1,"penaltyFaced":1}
    source=extract_players({"home":{"players":[{"player":{"id":44906,"position":"G"},"statistics":stats}]}})[0]
    assert source["metrics"]=={"penaltySave":1,"penaltyFaced":1}
    row={"minutes":90,"raw_stats":{"api_football":{"games":{"position":"G"},"penalty":{"saved":None}}}}
    data=match_input(row,{}, {},759,2998,None,source["metrics"])
    assert data.rigori_parati==1
    assert match_input(row,{}, {},759,2998,None).rigori_parati is None
    assert match_input(row,{"penalties_saved":0},{},759,2998,None,source["metrics"]).rigori_parati==0
    assert match_input(row,{}, {},759,2998,None,{"penaltySave":2,"penaltyFaced":1}).rigori_parati is None
    assert clean_metrics({"penaltySave":True,"penaltyFaced":1.5},"G")=={}
    assert clean_metrics(stats,"D")=={}

def test_partial_uses_league_rules_excludes_bench_and_never_treats_unknown_as_sv():
    rules={**RULES,"penalty_saved":5,"clean_sheet":0}
    people=[{"player_id":1,"role":"P"},{"player_id":2,"role":"D"},{"player_id":3,"role":"A"},{"player_id":4,"role":"C"}]
    enrich(people,{1:rating(inputs={**counters(),"rigori_parati":1}),
        2:rating(2,vt90=None,sv_reason=None),
        3:rating(3),4:rating(4,vt90=None,sv_reason="meno_di_15_minuti_senza_eventi_decisivi")},rules)
    result=partial({"starters":[1,2,4],"bench":[3]},people)
    assert result["points"]==12.3 and result["counted"]==1
    assert result["waiting_player_ids"]==[2] and result["sv_player_ids"]==[4]
    assert people[1]["provisional"]["appearance"]=="pending"
    assert people[2]["provisional"]["fantasy_vote"]==7.3

def test_missing_bonus_keeps_vt90_visible_without_inventing_fantavote():
    people=[{"player_id":1,"role":"P"}]
    enrich(people,{1:rating(inputs={**counters(),"rigori_parati":None})},RULES)
    assert people[0]["provisional"]["vt90"]==7.3
    assert people[0]["provisional"]["fantasy_pending"]
    assert partial({"starters":[1]},people)["points"] is None
    assert partial(None,people) is None

def test_only_completed_fixtures_are_read_and_ambiguous_identity_remains_unresolved():
    games=[{"match_id":10,"status":"FT"},{"match_id":11,"status":"2H"},{"match_id":12,"status":"NS"}]
    with patch("app.services.managed_league_provisional.rows",return_value=[rating(),rating(match_id=20),rating()]) as read:
        assert load_votes(Mock(),[{"player_id":1}],games)=={}
        assert read.call_args.kwargs["matches"]==[10]
    with patch("app.services.managed_league_provisional.rows") as read:
        assert load_votes(Mock(),[],games)=={}
        read.assert_not_called()

class ProvisionalAccessTests(ManagedLeagueDatabaseCase):
    def test_scoped_preview_http_basic_premium_admin_and_no_result_writes(self):
        self.league();self.assign();self.calendar()
        Lineups.save(self.lid,self.sid,self.rid,self.teams[0]["id"],self.owner,self.lineup())
        pid=self.lineup().starters[0]
        with patch("app.services.managed_league_provisional.load_votes",return_value={pid:rating(pid)}):
            # Opponent remains private before the deadline.
            with pytest.raises(Exception) as caught:
                Lineups.view(self.lid,self.sid,self.rid,self.teams[0]["id"],self.other)
            assert caught.value.status_code==403
            self.due()
            path=f"/api/leagues/{self.lid}/seasons/{self.sid}/rounds/{self.rid}/teams/{self.teams[0]['id']}"
            for user in [self.owner,self.other,self.admin]:
                with patch("app.services.auth_service.AuthService.user_from_request",return_value=user):
                    response=self.client.get(path,headers={"Authorization":"Bearer test-only"})
                assert response.status_code==200,response.text[:500]
                data=response.json()
                assert data["partial"]["counted"]==1 and data["result"] is None
                assert data["players"][0].get("provisional") is not None
            for user,status in [(None,401),({**self.other,"status":"suspended"},403),(self.outsider,404)]:
                with patch("app.services.auth_service.AuthService.user_from_request",return_value=user):
                    response=self.client.get(path,headers={"Authorization":"Bearer test-only"})
                assert response.status_code==status,response.text[:200]
            with self.engine.connect() as c:
                assert one(c,"SELECT count(*) AS n FROM league_results")["n"]==0
                assert one(c,"SELECT calculated_at FROM league_rounds WHERE id=:r",r=self.rid)["calculated_at"] is None
