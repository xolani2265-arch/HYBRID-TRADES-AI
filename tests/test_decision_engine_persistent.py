
from datetime import datetime, timedelta, timezone

import pytest

from hybrid_trades_ai.decision_engine import (
    MarketQuality,
    RiskAwareDecisionAssessment,
    evaluate_market_decision_with_risk,
)
from hybrid_trades_ai.decision_scoring import Evidence
from hybrid_trades_ai.risk_controller import RiskRequest
from hybrid_trades_ai.risk_state import (
    RECOVERY_CONFIRMATION,
    RiskStateStore,
)
from hybrid_trades_ai.strategy_router import StrategyCandidate


SAST = timezone(timedelta(hours=2))
NOW = datetime(2026, 11, 29, 14, 30, tzinfo=SAST)


def candidate():
    return StrategyCandidate(
        strategy="test_pa",
        family="PRICE_ACTION",
        symbol="frxEURUSD",
        instrument_class="FOREX",
        timeframe="M1",
        direction="BULLISH",
        observed_at=NOW,
        expires_after_seconds=30,
        evidence=(
            Evidence("bos", "BULLISH", "structure", 0.95, "swing_a"),
            Evidence("retest", "BULLISH", "confirmation", 0.95, "retest_a"),
            Evidence("momentum", "BULLISH", "momentum", 0.95, "momentum_a"),
        ),
        validated_for_symbol=True,
    )


def quality(**overrides):
    values = dict(
        observed_at=NOW,
        data_age_seconds=1.0,
        spread_price=0.1,
        commission_price=0.02,
        slippage_estimate_price=0.03,
        expected_target_price=1.0,
        market_available=True,
        symbol_specifications_valid=True,
    )
    values.update(overrides)
    return MarketQuality(**values)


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


def evaluate(store, **overrides):
    return evaluate_market_decision_with_risk(
        candidates=[candidate()],
        symbol="frxEURUSD",
        now=NOW,
        quality=quality(),
        risk_request=make_request(**overrides),
        state_store=store,
    )


def test_valid_market_and_persistent_risk_allow_research_signal(tmp_path):
    result = evaluate(make_store(tmp_path))

    assert isinstance(result, RiskAwareDecisionAssessment)
    assert result.action == "BUY"
    assert result.direction == "BULLISH"
    assert result.risk.allowed
    assert result.risk.approved_risk_cash == pytest.approx(50.0)
    assert result.research_only is True
    assert "risk_checked_research_signal_not_execution_authority" in result.reasons


def test_missing_persistent_state_forces_wait(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "missing.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )

    result = evaluate(store)

    assert result.action == "WAIT"
    assert result.direction == "NEUTRAL"
    assert not result.risk.allowed
    assert result.risk.approved_risk_cash == 0.0
    assert "persistent_risk_state_unavailable" in result.reasons


def test_recovery_lock_forces_wait(tmp_path):
    store = RiskStateStore(
        path=tmp_path / "risk_state.json",
        account_label="Deriv-Demo-Primary",
        server="Deriv-Demo",
        currency="USD",
    )
    store.recover(
        equity=10_000.0,
        now=NOW,
        reason="Testing decision integration",
        confirmation=RECOVERY_CONFIRMATION,
    )

    result = evaluate(store)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "persistent_recovery_lock_active" in result.reasons


@pytest.mark.parametrize(
    ("field", "expected_reason"),
    [
        ("daily_locked", "persistent_daily_lock_active"),
        ("weekly_locked", "persistent_weekly_lock_active"),
    ],
)
def test_persistent_loss_locks_force_wait(tmp_path, field, expected_reason):
    from dataclasses import replace

    store = make_store(tmp_path)
    state = store.load()
    store._write(replace(state, **{field: True}), allow_replace=True)

    result = evaluate(store)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert expected_reason in result.reasons


def test_daily_loss_in_persistent_state_forces_wait(tmp_path):
    from dataclasses import replace

    store = make_store(tmp_path)
    state = store.load()
    store._write(
        replace(state, daily_net_pnl=-200.0),
        allow_replace=True,
    )

    result = evaluate(store)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "daily_loss_limit_reached" in result.reasons


def test_market_quality_veto_prevents_risk_approval(tmp_path):
    store = make_store(tmp_path)

    result = evaluate_market_decision_with_risk(
        candidates=[candidate()],
        symbol="frxEURUSD",
        now=NOW,
        quality=quality(market_available=False),
        risk_request=make_request(),
        state_store=store,
    )

    assert result.action == "WAIT"
    assert result.direction == "NEUTRAL"
    assert not result.risk.allowed
    assert result.risk.approved_risk_cash == 0.0
    assert "market_unavailable" in result.reasons


def test_no_strategy_candidate_prevents_risk_approval(tmp_path):
    store = make_store(tmp_path)

    result = evaluate_market_decision_with_risk(
        candidates=[],
        symbol="frxEURUSD",
        now=NOW,
        quality=quality(),
        risk_request=make_request(),
        state_store=store,
    )

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "market_or_strategy_decision_not_actionable" in result.reasons


def test_maximum_open_positions_forces_wait(tmp_path):
    store = make_store(tmp_path)

    result = evaluate(store, open_position_count=5)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "maximum_open_positions_reached" in result.reasons


def test_combined_open_risk_exhaustion_forces_wait(tmp_path):
    store = make_store(tmp_path)

    result = evaluate(store, open_risk_cash=200.0)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "combined_open_risk_budget_exhausted" in result.reasons


def test_wrong_account_state_forces_wait(tmp_path):
    original = make_store(tmp_path)

    wrong_account = RiskStateStore(
        path=original.path,
        account_label="Different-Account",
        server="Deriv-Demo",
        currency="USD",
    )

    result = evaluate(wrong_account)

    assert result.action == "WAIT"
    assert not result.risk.allowed
    assert "persistent_risk_state_unavailable" in result.reasons


def test_risk_aware_decision_never_authorizes_execution(tmp_path):
    result = evaluate(make_store(tmp_path))

    assert result.research_only is True
    assert result.risk.research_only is True
    assert "risk_checked_research_signal_not_execution_authority" in result.reasons
