"""Regression cases for lineup labels, competition aliases and explicit SV."""
from unittest.mock import patch
from types import SimpleNamespace
import pytest
from app.analysis.fantacalcio_form import FantasyMatch,calculate_window,calculate_iff
from app.services.fantacalcio_form_adapter import fantasy_match
from app.services.player_summary_service import PlayerSummaryService

def test_explicit_sv_does_not_block_a_known_window_but_missing_vote_still_does():
    matches=[FantasyMatch(1,True,base_rating=6),FantasyMatch(2,True,base_rating=7),
             FantasyMatch(3,True,without_vote=True)]
    result=calculate_window(matches)
    assert result.score==6.5 and result.without_vote==1 and result.played==2
    assert calculate_iff(matches,[FantasyMatch(4,True,base_rating=6)]).delta==.5
    assert calculate_window([FantasyMatch(3,True)]).score is None

def test_sv_requires_explicit_provider_flag_and_never_discards_a_provided_vote():
    row={"match_id":1,"played":True,"minutes":2,"rating":None}
    assert not fantasy_match(row)[0].without_vote
    assert fantasy_match({**row,"api_vote_status":"sv"})[0].without_vote
    supplied=fantasy_match({**row,"api_vote_status":"sv"},{"fantavoto":7})[0]
    assert not supplied.without_vote and calculate_window([supplied]).score==7

def test_all_sv_counts_as_no_fantasy_appearance_with_actual_calendar_kept():
    result=calculate_window([FantasyMatch(i,True,without_vote=True) for i in range(3)])
    assert result.calendar_games==3 and result.without_vote==3
    assert result.played==0 and result.score==0

def test_series_a_aliases_count_together_without_including_cups():
    rows=[{"competition":name,"date":"30.11.26"} for name in
          ["Serie A","Serie A (Italia)","Coppa Italia","Serie B"]]
    with patch("app.services.team_match_service.TeamMatchService.list",return_value=rows):
        assert PlayerSummaryService._team_match_count("Milan",season="2026-2027",competition="Serie A")==2
        assert PlayerSummaryService._team_match_count("Milan",season="2026-2027",competition="Serie A (Italia)")==2

def test_lineup_id_resolves_renamed_provider_label_without_fuzzy_guessing():
    from app.services.lineup_identity_service import LineupIdentityService
    identity=LineupIdentityService.__new__(LineupIdentityService)
    identity.aliases={1789:406};identity.names={406:"Diawara Sankhoun"}
    identity.identities={("api_football","467860"):identity.canonical(1789)}
    assert identity.player("api_football",{"id":467860,"name":"S. Bocoum"})=={
        "player_id":406,"name":"Diawara Sankhoun"}
    assert identity.player("diretta",{"id":467860,"name":"Unrelated"})["player_id"] is None
