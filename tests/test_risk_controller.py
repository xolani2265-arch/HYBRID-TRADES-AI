import pytest

from hybrid_trades_ai.risk_controller import RiskConfig, RiskRequest, evaluate_risk


def request(**overrides):
    values = dict(
        equity=10.0,
        daily_start_equity=10.0,
        weekly_start_equity=10.0,
        daily_net_pnl=0.0,
        weekly_net_pnl=0.0,
        open_risk_cash=0.0,
        open_position_count=0,
        consensus_count=2,
        market_safety_passed=True,
    )
    values.update(overrides)
    return RiskRequest(**values)


def test_two_engine_entry_is_capped_at_half_percent():
    result = evaluate_risk(request())
    assert result.allowed
    assert result.approved_risk_cash == pytest.approx(0.05)
    assert result.approved_risk_pct == pytest.approx(0.005)


def test_single_engine_requires_strict_confirmation_and_lower_cap():
    rejected = evaluate_risk(request(consensus_count=1))
    assert not rejected.allowed
    assert "single_engine_requires_strict_confirmation" in rejected.reasons

    accepted = evaluate_risk(request(
        consensus_count=1, single_engine_strict_confirmation=True
    ))
    assert accepted.allowed
    assert accepted.approved_risk_cash == pytest.approx(0.025)


def test_five_entries_share_two_percent_combined_open_risk_cap():
    cfg = RiskConfig()
    # Four existing entries already consume 1.8% of equity.
    result = evaluate_risk(request(open_position_count=4, open_risk_cash=0.18), cfg)
    assert result.allowed
    assert result.approved_risk_cash == pytest.approx(0.02)
    assert result.approved_risk_pct == pytest.approx(0.002)


def test_combined_open_risk_budget_exhausted_rejects_new_entry():
    result = evaluate_risk(request(open_risk_cash=0.20))
    assert not result.allowed
    assert "combined_open_risk_budget_exhausted" in result.reasons


def test_position_count_limit_is_enforced():
    result = evaluate_risk(request(open_position_count=5))
    assert not result.allowed
    assert "maximum_open_positions_reached" in result.reasons


def test_daily_loss_limit_is_two_percent_of_day_start_equity():
    result = evaluate_risk(request(daily_net_pnl=-0.20))
    assert not result.allowed
    assert "daily_loss_limit_reached" in result.reasons


def test_daily_loss_limit_scales_with_day_start_equity():
    result = evaluate_risk(request(
        equity=20.0, daily_start_equity=20.0, weekly_start_equity=20.0,
        daily_net_pnl=-0.40,
    ))
    assert not result.allowed
    assert "daily_loss_limit_reached" in result.reasons


def test_weekly_loss_limit_is_five_percent_of_week_start_equity():
    result = evaluate_risk(request(weekly_net_pnl=-0.50))
    assert not result.allowed
    assert "weekly_loss_limit_reached" in result.reasons


def test_hard_daily_profit_target_blocks_new_entries():
    result = evaluate_risk(request(daily_net_pnl=50.0))
    assert not result.allowed
    assert "daily_profit_target_reached" in result.reasons


def test_daily_profit_target_is_configurable_but_not_a_profit_forecast():
    cfg = RiskConfig(daily_profit_target_usd=1.0)
    result = evaluate_risk(request(daily_net_pnl=1.0), cfg)
    assert not result.allowed
    assert "daily_profit_target_reached" in result.reasons


def test_market_safety_veto_has_priority():
    result = evaluate_risk(request(market_safety_passed=False))
    assert not result.allowed
    assert "market_or_execution_safety_veto" in result.reasons


def test_duplicate_setup_is_rejected():
    result = evaluate_risk(request(duplicate_setup=True))
    assert not result.allowed
    assert "duplicate_setup" in result.reasons


def test_zero_consensus_is_rejected():
    result = evaluate_risk(request(consensus_count=0))
    assert not result.allowed
    assert "no_valid_engine_consensus" in result.reasons


def test_risk_budget_reduces_when_equity_falls():
    result = evaluate_risk(request(equity=8.0, daily_start_equity=10.0))
    assert result.allowed
    assert result.approved_risk_cash == pytest.approx(0.04)


@pytest.mark.parametrize(
    "overrides",
    [
        {"equity": 0.0},
        {"daily_start_equity": -1.0},
        {"open_risk_cash": -0.01},
        {"open_position_count": -1},
        {"consensus_count": -1},
        {"daily_net_pnl": float("nan")},
    ],
)
def test_invalid_account_inputs_are_rejected(overrides):
    with pytest.raises(ValueError):
        evaluate_risk(request(**overrides))


def test_invalid_risk_configuration_is_rejected():
    with pytest.raises(ValueError):
        evaluate_risk(request(), RiskConfig(max_combined_open_risk_pct=0.0))


def test_single_engine_cap_cannot_exceed_per_entry_cap():
    with pytest.raises(ValueError):
        evaluate_risk(request(), RiskConfig(
            max_risk_per_entry_pct=0.002, single_engine_max_risk_pct=0.003
        ))


@pytest.mark.parametrize(
    "overrides",
    [
        {"equity": True},
        {"daily_net_pnl": False},
        {"open_risk_cash": True},
        {"open_position_count": True},
        {"consensus_count": True},
        {"market_safety_passed": 1},
        {"single_engine_strict_confirmation": 1},
        {"duplicate_setup": 0},
    ],
)
def test_boolean_or_non_boolean_request_types_are_rejected(overrides):
    with pytest.raises(ValueError):
        evaluate_risk(request(**overrides))


@pytest.mark.parametrize(
    "config",
    [
        RiskConfig(max_risk_per_entry_pct=True),
        RiskConfig(single_engine_max_risk_pct=True),
        RiskConfig(max_open_positions=True),
        RiskConfig(daily_profit_target_usd=True),
    ],
)
def test_boolean_risk_configuration_values_are_rejected(config):
    with pytest.raises(ValueError):
        evaluate_risk(request(), config)