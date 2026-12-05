"""Match-scoped rating links never merge players or guess through ambiguity."""
import pytest
from app.services.rating_comparison_service import RatingComparisonService as Service, compatible_names

def appearance(pid,source,name,**extra):
    return dict(player_id=pid,source=source,name=name,team='Roma',date='07.11.26',
                home_team='AS Roma',away_team='Sassuolo',minutes=55,starter=True,rating=7 if source=='diretta' else 6.9,**extra)
def lookup(rows):
    return Service.associate(rows).get(Service.key(2,'07.11.26','Roma','Sassuolo'))

@pytest.mark.parametrize('short,full',[('E. Lulli','Lulli Emanuele'),('Y. Trepy','Trepy Yael'),
    ('A. Ndiaye','Ndiaye Abdoulaye'),('A. N&apos;Diaye',"Abdoulaye N’Diaye"),
    ('A. Konate','Konate Abdou-Salam'),('G. Kulla','Kulla Gabriel')])
def test_unique_fixture_participant_recovers_a_real_direct_vote(short,full):
    assert compatible_names(short,full)
    assert lookup([appearance(1,'diretta',full),appearance(2,'api_football',short)])==7

@pytest.mark.parametrize('changed',[{'date':'08.11.26'},{'away_team':'Lazio'},{'team':'Sassuolo'},
    {'minutes':59},{'starter':False},{'rating':None}])
def test_different_fixture_side_or_participation_never_fills_a_rating(changed):
    source={**appearance(1,'diretta','Lulli Emanuele'),**changed}
    assert lookup([source,appearance(2,'api_football','E. Lulli')]) is None

def test_one_minute_provider_difference_is_allowed_but_other_names_are_not():
    assert lookup([{**appearance(1,'diretta','Konate Abdou-Salam'),'minutes':56},
                   appearance(2,'api_football','A. Konate')])==7
    assert lookup([appearance(1,'diretta','Lulli Emanuele'),appearance(2,'api_football','F. Lulli')]) is None

def test_two_matching_people_are_ambiguous_even_if_only_one_has_matching_minutes():
    rows=[appearance(1,'diretta','Lulli Emanuele'),
          {**appearance(3,'diretta','Lulli Enrico'),'minutes':20},
          appearance(2,'api_football','E. Lulli')]
    assert lookup(rows) is None

def test_a_direct_identity_cannot_be_reused_for_another_api_player():
    rows=[appearance(1,'diretta','Lulli Emanuele'),appearance(1,'api_football','E. Lulli'),
          appearance(2,'api_football','E. Lulli')]
    assert lookup(rows) is None

def test_contradictory_records_are_not_averaged():
    rows=[appearance(1,'diretta','Lulli Emanuele'),{**appearance(1,'diretta','Lulli Emanuele'),'rating':8},
          appearance(2,'api_football','E. Lulli')]
    assert lookup(rows) is None

def test_full_local_profile_can_link_compound_surname():
    source=appearance(1,'diretta','Ndiaye Abdoulaye')
    target=appearance(2,'api_football','Unknown')
    profile={2:{'firstname':'Abdoulaye','lastname':"Niakhate N'Diaye"}}
    result=Service.associate([source,target],profiles=profile)
    assert result[Service.key(2,'07.11.26','Roma','Sassuolo')]==7

def test_established_alias_wins_even_when_participation_is_incomplete():
    source={**appearance(1,'diretta','Name'),'minutes':None,'starter':None}
    result=Service.associate([source],aliases={1:2})
    assert result[Service.key(2,'07.11.26','Roma','Sassuolo')]==7

def test_unknown_fixture_date_cannot_create_an_inferred_link():
    rows=[{**appearance(1,'diretta','Lulli Emanuele'),'date':None},
          {**appearance(2,'api_football','E. Lulli'),'date':None}]
    assert Service.key(2,None,'Roma','Sassuolo') not in Service.associate(rows)


@pytest.mark.parametrize("full,ascii_name",[
    ("Leo Skiri Østigård","Ostigard Leo"),("Rasmus Højlund","Hojlund Rasmus"),
    ("Sørloth Alexander","Alexander Sorloth"),("Þór Jónsson","Thor Jonsson"),
    ("Ægir Örn","Aegir Orn"),("Ðaniel Ås","Daniel As"),
    ("Kristaps Ķīķeris","Kristaps Kikeris"),("Černý Václav","Cerny Vaclav"),
    ("Janis Žukovskis","Janis Zukovskis"),("Ģirts Ābele","Girts Abele")])
def test_nordic_and_baltic_letters_preserve_fixture_and_participation_guards(full,ascii_name):
    assert compatible_names(full,ascii_name)
    assert lookup([appearance(1,"diretta",ascii_name),appearance(2,"api_football",full)])==7
    changed={**appearance(1,"diretta",ascii_name),"minutes":10}
    assert lookup([changed,appearance(2,"api_football",full)]) is None
