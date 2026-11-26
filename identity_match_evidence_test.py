from copy import deepcopy
from app.services.identity_match_evidence import initial_and_full_name,index_appearances,matching_appearances
from app.services.player_identity_service import PlayerIdentityService


def data(minutes=(57,27,45)):
    players=[{'id':1,'name':'Mendy Paul','team_id':5,'external_source':'diretta'},
             {'id':2,'name':'P. Mendy','team_id':5,'external_source':'api_football'},
             {'id':3,'name':'Paul Mendy','team_id':5,'external_source':'sofascore'}]
    identities=[{'player_id':2,'source':'api_football','external_id':'626704'}]
    profiles={'626704':{'payload':{'name':'P. Mendy','firstname':None,'lastname':None}}}
    rows=[{'player_id':p,'match_id':m,'minutes':value,'starter':value>40,'source':'diretta' if p==1 else 'api_football'} for p in (1,2) for m,value in enumerate(minutes,100)]
    return players,identities,profiles,rows


def test_incomplete_profile_requires_multiple_independent_playing_records():
    players,identities,profiles,rows=data()
    assert PlayerIdentityService.plan(players,identities,profiles)['clusters']==[]
    result=PlayerIdentityService.plan(players,identities,profiles,rows)
    assert result['duplicate_count']==2 and result['clusters'][0]['canonical_id']==1
    assert result['clusters'][0]['source_ids']==[2,3]
    assert len(result['clusters'][0]['appearance_evidence'][1])==3


def test_same_initial_surname_without_playing_evidence_is_insufficient():
    players,ids,profiles,rows=data()
    assert not PlayerIdentityService.plan(players,ids,profiles,rows[:4])['clusters']
    assert not matching_appearances(index_appearances(data((90,90,90))[3]),2,1)


def test_any_contradictory_record_rejects_automatic_match():
    players,ids,profiles,rows=data();rows[-1]['minutes']=46
    assert not PlayerIdentityService.plan(players,ids,profiles,rows)['clusters']


def test_other_club_or_wrong_given_initial_cannot_match():
    assert initial_and_full_name('P. Mendy','Mendy Paul')
    assert not initial_and_full_name('P. Mendy','Mendy Antoine')
    players,ids,profiles,rows=data();players[0]['team_id']=6;players[2]['team_id']=6
    assert not PlayerIdentityService.plan(players,ids,profiles,rows)['clusters']


def test_two_matching_local_people_are_not_silently_joined():
    players,ids,profiles,rows=data();players.append({'id':4,'name':'Mendy Pierre','team_id':5,'external_source':'diretta'})
    rows.extend([{**r,'player_id':4} for r in rows if r['player_id']==1])
    result=PlayerIdentityService.plan(players,ids,profiles,rows)
    assert not result['clusters'] and result['unresolved'][0]['reason']=='multiple_diretta_identities'


def test_conflicting_broad_roles_require_explicit_review():
    players,ids,profiles,rows=data();players[0]['position']='forward';players[1]['position']='midfielder'
    assert not PlayerIdentityService.plan(players,ids,profiles,rows)['clusters']
