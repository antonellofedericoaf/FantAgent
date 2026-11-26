"""Roster proposals, stale edits and half-star presentation rules."""
from datetime import datetime, timezone
from unittest.mock import Mock, patch
import pytest

from app.services.saved_fantasy_squad_service import SavedFantasySquadService, SquadConflictError
from app.services.squad_quality_service import SquadQualityService


@pytest.mark.parametrize('score,expected', [(0,.5),(10,.5),(20,1),(30,1.5),(40,2),(50,2.5),(60,3),(70,3.5),(80,4),(90,4.5),(100,5),(-8,.5),(150,5)])
def test_half_star_scale_and_quality_description(score, expected):
    review = SquadQualityService.review({'average_quality':score,'complete':True})
    assert review['stars'] == expected
    assert review['label'] and review['description'] and review['basis']


def test_review_explains_strong_and_weak_departments_and_partial_roster():
    result={'average_quality':65,'complete':False,'by_role':{'p':[{'quality_score':40}],'a':[{'quality_score':90}]}}
    review=SquadQualityService.review(result)
    assert 'provvisoria' in review['label']
    assert 'attaccanti' in review['description'] and 'portieri' in review['description']


@pytest.fixture
def service():
    obj=SavedFantasySquadService(squad_service=Mock())
    obj.get=Mock(return_value={'external_player_ids':[1,2,3], 'updated_at':'2026-11-17T10:00:00+00:00'})
    obj.update=Mock(return_value={'id':7})
    return obj


def test_apply_passes_final_ids_owner_and_version_to_validated_update(service):
    result=service.apply_changes(7,[1],[4],'2026-11-17T10:00:00Z',22)
    assert result=={'id':7}
    service.get.assert_called_once_with(7,22)
    service.update.assert_called_once_with(7,[2,3,4],owner_user_id=22,expected_updated_at='2026-11-17T10:00:00Z')


@pytest.mark.parametrize('outgoing,incoming', [([],[]),([1,1],[4,5]),([1],[4,4]),([1],[2]),([5],[4]),([1,2],[4]),([1,2,3,4,5],[6,7,8,9,10])])
def test_apply_rejects_invalid_or_non_owned_operations_without_writes(service,outgoing,incoming):
    with pytest.raises(ValueError):service.apply_changes(7,outgoing,incoming,'2026-11-17T10:00:00Z',22)
    service.update.assert_not_called()


def test_apply_rejects_old_proposal_before_update(service):
    with pytest.raises(SquadConflictError):service.apply_changes(7,[1],[4],'2026-11-16T10:00:00Z',22)
    service.update.assert_not_called()


def test_update_checks_locked_version_and_rolls_back_on_concurrent_edit():
    obj=SavedFantasySquadService(squad_service=Mock())
    obj.get=Mock(return_value={'season':'2026-2027','market_budget':30,'updated_at':'2026-11-17T10:00:00+00:00'})
    obj._validate_roster=Mock(return_value=[{'external_player_id':1,'classic_current':1}])
    obj.squad_service.pool.return_value=[]
    obj._squad_row=Mock(return_value={'updated_at':datetime(2026,11,17,11,tzinfo=timezone.utc)})
    db=Mock()
    with patch('app.services.saved_fantasy_squad_service.SessionLocal',return_value=db):
        with pytest.raises(SquadConflictError):obj.update(7,[1],owner_user_id=22,expected_updated_at='2026-11-17T10:00:00Z')
    obj._squad_row.assert_called_once_with(db,7,22,for_update=True)
    db.execute.assert_not_called();db.commit.assert_not_called();db.rollback.assert_called_once();db.close.assert_called_once()
