
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from hybrid_trades_ai.risk_controller import (
    RiskRequest,
    evaluate_risk_with_persistent_state,
)
from hybrid_trades_ai.risk_state import (
    RECOVERY_CONFIRMATION,
    RiskStateStore,
)


SAST = timezone(timedelta(hours=2))
NOW = datetime(2026, 11, 29, 14, 30, tzinfo=SAST)


def make_request(**overrides):
    values = dict(
        equity=10_000.0,
        daily_start_equity=10_000.0,
        weekly_start_equity=10_000.0,
        daily_net_pnl=0.0,
        weekly_net_pnl=0.0,
        open_risk_cash=0.0,
        open_position_count=0,
        consensus_count=2,
        market_safety_passed=True,
    )
    values.update(overrides)
    return RiskRequest(**values)


def make_store(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "risk_state.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )
    store.initialize(equity=10_000.0, now=NOW)
    return store


def set_persistent_lock(store, field):
    state = store.load()
    updated = replace(state, **{field: True})
    store._write(updated, allow_replace=True)


def test_missing_persistent_state_blocks_entry(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "missing.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert "persistent_risk_state_unavailable" in result.reasons


def test_valid_persistent_state_allows_normal_risk_assessment(tmp_path):
    store = make_store(tmp_path)

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert result.allowed
    assert result.approved_risk_cash == pytest.approx(50.0)


def test_recovery_locked_state_blocks_entry(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "risk_state.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )
    store.recover(
        equity=10_000.0,
        now=NOW,
        reason="Testing recovery lock",
        confirmation=RECOVERY_CONFIRMATION,
    )

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert "persistent_recovery_lock_active" in result.reasons


@pytest.mark.parametrize(
    ("field", "expected_reason"),
    [
        ("daily_locked", "persistent_daily_lock_active"),
        ("weekly_locked", "persistent_weekly_lock_active"),
    ],
)
def test_persistent_loss_locks_block_entry(
    tmp_path, field, expected_reason
):
    store = make_store(tmp_path)
    set_persistent_lock(store, field)

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert expected_reason in result.reasons


def test_stale_daily_or_weekly_period_blocks_entry(tmp_path):
    store = make_store(tmp_path)
    next_day = datetime(2026, 11, 30, 9, 0, tzinfo=SAST)

    result = evaluate_risk_with_persistent_state(
        make_request(), store, next_day
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert "persistent_risk_state_period_stale" in result.reasons


def test_persistent_pnl_is_authoritative_over_request_values(tmp_path):
    store = make_store(tmp_path)

    # The caller attempts to supply a more favourable P&L figure.
    # The saved state remains authoritative.
    state = store.load()
    updated = replace(state, daily_net_pnl=-200.0)
    store._write(updated, allow_replace=True)

    result = evaluate_risk_with_persistent_state(
        make_request(daily_net_pnl=0.0), store, NOW
    )

    assert not result.allowed
    assert "daily_loss_limit_reached" in result.reasons


def test_persistent_starting_equity_is_authoritative(tmp_path):
    store = make_store(tmp_path)

    state = store.load()
    updated = replace(
        state,
        daily_start_equity=10_000.0,
        daily_net_pnl=-200.0,
    )
    store._write(updated, allow_replace=True)

    result = evaluate_risk_with_persistent_state(
        make_request(
            daily_start_equity=1_000_000.0,
            daily_net_pnl=0.0,
        ),
        store,
        NOW,
    )

    assert not result.allowed
    assert "daily_loss_limit_reached" in result.reasons


def test_persistent_state_failure_returns_zero_risk(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "corrupted.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )
    store.path.write_text("{broken-json", encoding="utf-8")

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert "persistent_risk_state_unavailable" in result.reasons


def test_wrong_account_state_blocks_entry(tmp_path):
    original_store = make_store(tmp_path)

    other_account_store = RiskStateStore(
        path=original_store.path,
        account_label="Different-Account",
        server="Deriv-Demo",
        currency="USD",
    )

    result = evaluate_risk_with_persistent_state(
        make_request(), other_account_store, NOW
    )

    assert not result.allowed
    assert result.approved_risk_cash == 0.0
    assert "persistent_risk_state_unavailable" in result.reasons


def test_integrated_assessment_remains_research_only(tmp_path):
    store = make_store(tmp_path)

    result = evaluate_risk_with_persistent_state(
        make_request(), store, NOW
    )

    assert result.research_only is True
