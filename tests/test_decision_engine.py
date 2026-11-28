from datetime import datetime, timedelta, timezone

import pytest

from hybrid_trades_ai.decision_engine import (
    MarketGateConfig, MarketQuality, evaluate_market_decision,
)
from hybrid_trades_ai.decision_scoring import Evidence
from hybrid_trades_ai.strategy_router import StrategyCandidate


NOW = datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc)


def candidate(direction="BULLISH"):
    return StrategyCandidate(
        strategy="test_pa", family="PRICE_ACTION", symbol="frxEURUSD",
        instrument_class="FOREX", timeframe="M1", direction=direction,
        observed_at=NOW, expires_after_seconds=30,
        evidence=(
            Evidence("bos", "BULLISH", "structure", 0.95, "swing_a"),
            Evidence("retest", "BULLISH", "confirmation", 0.95, "retest_a"),
            Evidence("momentum", "BULLISH", "momentum", 0.95, "momentum_a"),
        ),
        validated_for_symbol=True,
    )


def quality(**overrides):
    values = dict(
        observed_at=NOW, data_age_seconds=1.0, spread_price=0.1,
        commission_price=0.02, slippage_estimate_price=0.03,
        expected_target_price=1.0, market_available=True,
        symbol_specifications_valid=True,
    )
    values.update(overrides)
    return MarketQuality(**values)


def test_valid_market_quality_allows_research_route_only():
    result = evaluate_market_decision([candidate()], "frxEURUSD", NOW, quality())
    assert result.action == "BUY"
    assert result.direction == "BULLISH"
    assert result.cost_to_target_ratio == pytest.approx(0.15)
    assert result.research_only is True


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"market_available": False}, "market_unavailable"),
        ({"symbol_specifications_valid": False}, "symbol_specifications_unverified"),
        ({"data_age_seconds": 8}, "market_data_stale"),
        ({"observed_at": NOW - timedelta(seconds=8)}, "market_observation_stale"),
        ({"observed_at": NOW + timedelta(seconds=5)}, "market_timestamp_in_future"),
        ({"expected_target_price": 0}, "expected_target_missing_or_invalid"),
        ({"spread_price": 0.3}, "transaction_cost_exceeds_target_budget"),
    ],
)
def test_market_quality_vetoes_return_wait(overrides, reason):
    result = evaluate_market_decision(
        [candidate()], "frxEURUSD", NOW, quality(**overrides)
    )
    assert result.action == "WAIT"
    assert result.direction == "NEUTRAL"
    assert reason in result.reasons


def test_cost_gate_includes_spread_commission_and_slippage():
    result = evaluate_market_decision(
        [candidate()], "frxEURUSD", NOW,
        quality(spread_price=0.08, commission_price=0.07,
                slippage_estimate_price=0.06, expected_target_price=1.0),
        gate_config=MarketGateConfig(maximum_cost_to_target_ratio=0.20),
    )
    assert result.action == "WAIT"
    assert result.estimated_cost_price == pytest.approx(0.21)
    assert "transaction_cost_exceeds_target_budget" in result.reasons


def test_missing_candidate_stays_wait_even_with_good_market_quality():
    result = evaluate_market_decision([], "frxEURUSD", NOW, quality())
    assert result.action == "WAIT"
    assert "no_candidate_for_symbol" in result.reasons


def test_invalid_market_quality_numbers_are_rejected():
    with pytest.raises(ValueError):
        evaluate_market_decision(
            [candidate()], "frxEURUSD", NOW, quality(spread_price=-0.1)
        )


def test_naive_market_timestamp_is_rejected():
    with pytest.raises(ValueError):
        evaluate_market_decision(
            [candidate()], "frxEURUSD", NOW,
            quality(observed_at=datetime(2026, 11, 28, 17, 0)),
        )


def test_direction_mismatch_between_candidate_and_evidence_is_vetoed():
    result = evaluate_market_decision(
        [candidate(direction="BEARISH")], "frxEURUSD", NOW, quality()
    )
    assert result.action == "WAIT"
    assert "candidate_direction_disagrees_with_scored_evidence" in (
        result.route.candidates[0].reasons
    )
