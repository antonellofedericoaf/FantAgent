"""Plan preview and failed-reservation tests; DB/provider calls are mocked."""
from copy import deepcopy
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from app.services.entitlement_service import EntitlementService as E
from app.services.plan_access_service import PlanAccessService as P, restrict_form


BASIC = {"id": 901, "role": "user", "plan": "basic", "status": "active"}
PREMIUM = {**BASIC, "plan": "premium"}
ADMIN = {**BASIC, "role": "admin"}


def canonical():
    # Repeated player IDs must not take the places of distinct players.
    return [
        {"player_id": identity, "nested": {"score": identity}}
        for identity in (1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
    ]


def test_basic_first_seven_unique_ids_not_first_seven_rows():
    full = canonical()
    visible, metadata = P.restrict_form(BASIC, full, full)
    assert {row["player_id"] for row in visible} == set(range(1, 8))
    assert metadata == {
        "locked": True, "visible": 7, "total": 10, "limit": 7,
        "feature": "player_form", "upgrade_url": "/premium",
    }
    assert [row["player_id"] for row in visible] == [1, 1, 2, 3, 4, 5, 6, 7]


def test_different_filters_windows_and_modes_never_unlock_new_ids():
    full = canonical()
    # Main supplies the same authoritative ranking to every view. The new
    # filtered order cannot grant identities 8+ a fresh seven-slot preview.
    requests = (
        [{"player_id": i, "mode": "standard"} for i in range(10, 0, -1)],
        [{"player_id": i, "window": 30} for i in (8, 9, 10)],
        [{"player_id": i, "mode": "serie-a", "role": "forward"} for i in (10, 6, 8, 3)],
        [{"player_id": 99, "trend": "rising"}],
    )
    expected = ([7, 6, 5, 4, 3, 2, 1], [], [6, 3], [])
    for rows, ids in zip(requests, expected):
        visible, metadata = restrict_form(BASIC, rows, full)
        assert [row["player_id"] for row in visible] == ids
        assert metadata["locked"]
        assert metadata["visible"] == len(set(ids))
        assert metadata["total"] == 10


def test_new_filter_ids_fail_closed_even_for_short_or_empty_canonical_data():
    rows = [{"player_id": 99}]
    for full in ([], [{"player_id": 1}]):
        visible, metadata = P.restrict_form(BASIC, rows, full)
        assert visible == []
        assert metadata["locked"]
        assert metadata["total"] == len(full)


def test_inputs_and_nested_shared_caches_are_immutable():
    full = canonical()
    requested = [{"player_id": 2, "nested": {"scores": [1, 2]}}]
    before_full, before_request = deepcopy(full), deepcopy(requested)
    rows, metadata = P.restrict_form(BASIC, requested, full)
    rows[0]["nested"]["scores"].append(99)
    metadata["limit"] = -1
    assert full == before_full
    assert requested == before_request


@pytest.mark.parametrize("user", [PREMIUM, ADMIN, {**BASIC, "plan": "pro"}])
def test_premium_and_admin_bypass_with_full_deep_copy(user):
    full = canonical()
    requested = [{"player_id": 99, "nested": [1]}, {"player_id": None, "nested": [2]}]
    before = deepcopy(requested)
    with patch("app.services.entitlement_service.engine") as db:
        rows, metadata = P.restrict_form(user, requested, full)
    assert rows == requested
    rows[0]["nested"].append(99)
    assert requested == before
    assert metadata["locked"] is False
    assert metadata["limit"] is None
    assert metadata["feature"] == "player_form"
    db.begin.assert_not_called()
    db.connect.assert_not_called()


@pytest.mark.parametrize("user", [None, {**BASIC, "status": "suspended"}, {**PREMIUM, "status": "suspended"}, {**ADMIN, "status": "suspended"}])
def test_anonymous_and_suspended_sessions_cannot_get_a_preview(user):
    with pytest.raises(HTTPException) as exc:
        P.restrict_form(user, [], canonical())
    assert exc.value.status_code == 401


def test_string_and_integer_ids_match_but_missing_ids_never_grant_access():
    full = [
        {"player_id": None}, {"player": "Missing"}, {"player_id": ""},
        *({"player_id": i} for i in range(1, 9)),
    ]
    requested = [
        {"player_id": "7"}, {"player_id": 8}, {"player_id": False},
        {"player_id": None}, {"player": "Missing"}, {"player_id": {"id": 1}},
    ]
    rows, metadata = P.restrict_form(BASIC, requested, full)
    assert rows == [{"player_id": "7"}]
    assert metadata["visible"] == 1
    assert metadata["total"] == 8


def test_short_canonical_dataset_is_unlocked_and_has_honest_counts():
    rows = [{"player_id": 1}, {"player_id": 2}]
    visible, metadata = P.restrict_form(BASIC, rows, rows)
    assert visible == rows
    assert metadata["locked"] is False
    assert (metadata["visible"], metadata["total"], metadata["limit"]) == (2, 2, 7)
    assert P.restrict_form(BASIC, [], [])[1]["locked"] is False


def test_generic_identity_gate_uses_feature_limit():
    full = [{"fixture_id": 1}, {"fixture_id": 1}, {"fixture_id": 2}]
    rows, metadata = P.restrict_rows(BASIC, full[::-1], full, "probable_lineups", "fixture_id")
    assert rows == [{"fixture_id": 1}, {"fixture_id": 1}]
    assert (metadata["visible"], metadata["total"], metadata["limit"]) == (1, 2, 1)


def usage(day=None, **changes):
    today = datetime.now(ZoneInfo("Europe/Rome")).date()
    return {
        "user_id": BASIC["id"], "feature": "analysis", "used": 1,
        "remaining": 2, "limit": 3, "day": (day or today).isoformat(),
        "timezone": "Europe/Rome", **changes,
    }


def db_mock(scalar):
    db = MagicMock()
    connection = db.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar.return_value = scalar
    return db, connection


def test_refund_is_atomic_guarded_and_successfully_returns_zero():
    db, connection = db_mock(0)
    receipt = usage()
    before = deepcopy(receipt)
    with patch("app.services.entitlement_service.engine", db):
        assert E.refund_analysis(BASIC, receipt) is True
    db.begin.assert_called_once_with()
    db.connect.assert_not_called()
    connection.execute.assert_called_once()
    query, params = connection.execute.call_args.args
    sql = " ".join(str(query).split())
    assert "UPDATE entitlement_daily_usage SET used = used - 1" in sql
    assert "user_id = :id AND usage_day = :day" in sql
    assert "feature = 'analysis' AND used > 0" in sql
    assert "RETURNING used" in sql
    assert params == {"id": BASIC["id"], "day": date.fromisoformat(receipt["day"])}
    assert receipt == before
    assert E.LIMITS["analysis"] == 3


def test_refund_uses_original_reservation_day_after_midnight():
    yesterday = datetime.now(ZoneInfo("Europe/Rome")).date() - timedelta(days=1)
    db, connection = db_mock(1)
    with patch("app.services.entitlement_service.engine", db):
        assert E.refund_analysis(BASIC, usage(day=yesterday))
    assert connection.execute.call_args.args[1]["day"] == yesterday


def test_refund_does_not_depend_on_current_counter_equaling_reservation_ordinal():
    db, connection = db_mock(2)
    with patch("app.services.entitlement_service.engine", db):
        assert E.refund_analysis(BASIC, usage(used=1))
    # Other reservations can move the counter from 1 to 3 before this refund.
    sql = str(connection.execute.call_args.args[0])
    assert "used = :used" not in sql
    assert "used = :reserved" not in sql


@pytest.mark.parametrize("scalar", [None, 0, 1, 2])
def test_refund_result_distinguishes_zero_from_no_row(scalar):
    db, connection = db_mock(scalar)
    with patch("app.services.entitlement_service.engine", db):
        assert E.refund_analysis(BASIC, usage()) is (scalar is not None)


@pytest.mark.parametrize("receipt", [
    None, {}, [], {"day": "bad", "used": 1},
    usage(user_id=902), usage(feature="deals"),
    usage(used=0), usage(used=4), usage(used=True), usage(used="1"),
    usage(day=datetime.now(ZoneInfo("Europe/Rome")).date() + timedelta(days=1)),
])
def test_missing_invalid_or_foreign_receipts_do_not_write(receipt):
    db, _ = db_mock(0)
    with patch("app.services.entitlement_service.engine", db):
        assert E.refund_analysis(BASIC, receipt) is False
    db.begin.assert_not_called()


@pytest.mark.parametrize("user", [PREMIUM, ADMIN])
def test_unmetered_analysis_receipts_need_no_refund(user):
    with patch("app.services.entitlement_service.engine") as db:
        assert E.consume_analysis(user) is None
        assert E.refund_analysis(user, None) is False
    db.begin.assert_not_called()


@pytest.mark.parametrize("user", [None, {**BASIC, "status": "suspended"}])
def test_refund_rejects_invalid_sessions_without_writing(user):
    with patch("app.services.entitlement_service.engine") as db:
        with pytest.raises(HTTPException) as exc:
            E.refund_analysis(user, usage())
    assert exc.value.status_code == 401
    db.begin.assert_not_called()


def test_refund_database_failure_propagates_through_transaction_guard():
    db, connection = db_mock(0)
    connection.execute.side_effect = RuntimeError("offline transaction failure")
    with patch("app.services.entitlement_service.engine", db):
        with pytest.raises(RuntimeError, match="offline transaction failure"):
            E.refund_analysis(BASIC, usage())
    exit_args = db.begin.return_value.__exit__.call_args.args
    assert exit_args[0] is RuntimeError


def test_consume_receipt_keeps_three_daily_quota_and_refund_ownership():
    db, connection = db_mock(2)
    with patch("app.services.entitlement_service.engine", db):
        receipt = E.consume_analysis(BASIC)
    assert receipt["used"] == 2
    assert receipt["remaining"] == 1
    assert receipt["limit"] == 3
    assert receipt["user_id"] == BASIC["id"]
    assert receipt["feature"] == "analysis"
    query, params = connection.execute.call_args_list[0].args
    assert params["limit"] == 3
    assert "WHERE entitlement_daily_usage.used < :limit" in str(query)
    assert db.begin.call_count == 1


@pytest.fixture(autouse=True)
def default_plan_configuration(monkeypatch):
    from app.services.plan_settings_service import PlanSettingsService
    monkeypatch.setattr(PlanSettingsService,'get',classmethod(lambda cls: {'price_cents':899,'revision':1,'currency':'EUR','interval':'month','limits':dict(cls.DEFAULT_LIMITS)}))
