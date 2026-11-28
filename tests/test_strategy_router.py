from datetime import datetime, timedelta, timezone

import pytest

from hybrid_trades_ai.decision_scoring import Evidence
from hybrid_trades_ai.strategy_router import (
    RouteConfig, StrategyCandidate, evaluate_candidate, route_candidates,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def evidence(direction="BULLISH"):
    return (
        Evidence("confirmed_structure", direction, "structure", 1.0, "swing"),
        Evidence("retest_confirmation", direction, "confirmation", 1.0, "retest"),
        Evidence("momentum", direction, "momentum", 1.0, "momentum"),
    )


def candidate(
    strategy="PA_break_retest", family="PRICE_ACTION", direction="BULLISH",
    observed_at=NOW, instrument_class="FOREX", validated=True,
    session_reference=None, symbol="EURUSD",
):
    return StrategyCandidate(
        strategy=strategy, family=family, symbol=symbol,
        instrument_class=instrument_class, timeframe="M1", direction=direction,
        observed_at=observed_at, expires_after_seconds=30,
        evidence=evidence(direction), validated_for_symbol=validated,
        session_reference=session_reference, setup_id="setup-001",
    )


def test_router_selects_highest_scoring_eligible_candidate():
    result = route_candidates([
        candidate(),
        candidate("ICT_sweep_displacement", "ICT_SMC"),
    ], "EURUSD", NOW)
    assert result.action == "BUY"
    assert result.selected is not None
    assert result.selected.family in {"PRICE_ACTION", "ICT_SMC"}
    assert result.research_only


def test_router_blocks_close_opposing_strategy_candidates():
    result = route_candidates([
        candidate(),
        candidate("ICT_reversal", "ICT_SMC", "BEARISH"),
    ], "EURUSD", NOW)
    assert result.action == "WAIT"
    assert "opposing_strategy_candidates_within_conflict_margin" in result.reasons


def test_stale_candidate_is_rejected():
    result = evaluate_candidate(candidate(observed_at=NOW - timedelta(seconds=31)), NOW)
    assert result.action == "WAIT"
    assert "candidate_stale_or_expired" in result.reasons


def test_unvalidated_symbol_candidate_is_rejected():
    result = evaluate_candidate(candidate(validated=False), NOW)
    assert result.action == "WAIT"
    assert "strategy_not_validated_for_symbol" in result.reasons


def test_714_is_restricted_to_forex_and_researched_session_reference():
    valid = candidate("714_op_retest", "SEVEN_FOURTEEN", session_reference="SAST_1300_OP")
    assert evaluate_candidate(valid, NOW).action == "BUY"
    synthetic = candidate(
        "714_synthetic", "SEVEN_FOURTEEN", instrument_class="SYNTHETIC",
        session_reference="SAST_1300_OP",
    )
    rejected = evaluate_candidate(synthetic, NOW)
    assert rejected.action == "WAIT"
    assert "714_restricted_to_forex_until_separately_validated" in rejected.reasons
    wrong_window = candidate(
        "714_wrong_window", "SEVEN_FOURTEEN", session_reference="SAST_0700_OP"
    )
    assert "714_requires_validated_sast_1300_opening_price_window" in (
        evaluate_candidate(wrong_window, NOW).reasons
    )


def test_future_naive_timestamp_and_disabled_family_are_rejected():
    future = candidate(observed_at=NOW + timedelta(seconds=5))
    assert "candidate_timestamp_in_future" in evaluate_candidate(future, NOW).reasons
    naive = candidate(observed_at=datetime(2026, 11, 28, 12, 0))
    assert "naive_candidate_timestamp" in evaluate_candidate(naive, NOW).reasons
    disabled = RouteConfig(allowed_families=("PRICE_ACTION",))
    result = evaluate_candidate(candidate(family="ICT_SMC"), NOW, disabled)
    assert "strategy_family_disabled" in result.reasons


def test_wrong_symbol_candidates_are_not_routed():
    result = route_candidates([candidate(symbol="GBPUSD")], "EURUSD", NOW)
    assert result.action == "WAIT"
    assert result.reasons == ("no_candidate_for_symbol",)


def test_missing_or_neutral_candidate_direction_waits():
    result = evaluate_candidate(candidate(direction="NEUTRAL"), NOW)
    assert result.action == "WAIT"
    assert "candidate_direction_not_actionable" in result.reasons


def test_router_rejects_naive_now_and_invalid_config():
    with pytest.raises(ValueError):
        route_candidates([], "EURUSD", datetime(2026, 11, 28, 12, 0))
    with pytest.raises(ValueError):
        route_candidates([], "EURUSD", NOW, RouteConfig(maximum_signal_age_seconds=0))
