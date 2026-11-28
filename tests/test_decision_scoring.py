import pytest

from hybrid_trades_ai.decision_scoring import (
    Evidence,
    ScoringConfig,
    score_evidence,
)


def ev(name, direction, category, strength=1.0, group=None):
    return Evidence(name, direction, category, strength, group or name)


def test_independent_bullish_categories_can_pass_heuristic_threshold():
    result = score_evidence([
        ev("higher_highs_lows", "BULLISH", "structure"),
        ev("break_retest_hold", "BULLISH", "confirmation"),
        ev("ema_momentum", "BULLISH", "momentum"),
    ])
    assert result.action == "BUY"
    assert result.direction == "BULLISH"
    assert result.score == 0.85
    assert result.research_only


def test_correlated_signals_in_same_group_do_not_double_count():
    result = score_evidence([
        ev("bos", "BULLISH", "structure", 0.8, "same_swing_break"),
        ev("swing_breakout", "BULLISH", "structure", 1.0, "same_swing_break"),
        ev("retest", "BULLISH", "confirmation"),
    ])
    assert result.bullish_score == pytest.approx(0.65)
    assert result.evidence_used.count("swing_breakout") == 1


def test_opposing_categories_reduce_score_and_can_force_wait():
    result = score_evidence([
        ev("bull_structure", "BULLISH", "structure"),
        ev("bear_context", "BEARISH", "context"),
    ])
    assert result.action == "WAIT"
    assert result.direction == "NEUTRAL"
    assert "directional_margin_too_small" in result.reasons


def test_hard_veto_always_returns_wait():
    result = score_evidence(
        [ev("strong_bull", "BULLISH", "structure"), ev("confirm", "BULLISH", "confirmation")],
        veto_reasons=("stale_market_data", "spread_abnormal"),
    )
    assert result.action == "WAIT"
    assert result.score == 0
    assert "veto:stale_market_data" in result.reasons


def test_one_category_alone_cannot_pass_even_with_max_strength():
    result = score_evidence([ev("bos", "BULLISH", "structure")])
    assert result.action == "WAIT"
    assert "insufficient_independent_categories" in result.reasons


def test_neutral_and_zero_strength_evidence_are_ignored():
    result = score_evidence([
        ev("unclear", "NEUTRAL", "structure"),
        ev("zero", "BULLISH", "confirmation", 0.0),
    ])
    assert result.action == "WAIT"
    assert result.evidence_used == ()


@pytest.mark.parametrize("weights", [
    {"structure": 0.5, "confirmation": 0.4},
    {"structure": 0, "confirmation": 1},
])
def test_invalid_category_weights_are_rejected(weights):
    with pytest.raises(ValueError):
        score_evidence([], ScoringConfig(category_weights=weights))


def test_invalid_strength_is_rejected():
    with pytest.raises(ValueError):
        score_evidence([ev("bad", "BULLISH", "structure", 1.1)])


def test_custom_thresholds_are_applied():
    cfg = ScoringConfig(minimum_score=0.9, minimum_supporting_categories=2)
    result = score_evidence([
        ev("structure", "BULLISH", "structure"),
        ev("confirm", "BULLISH", "confirmation"),
    ], cfg)
    assert result.action == "WAIT"
    assert "score_below_threshold" in result.reasons
