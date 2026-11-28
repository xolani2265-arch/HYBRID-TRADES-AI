import pandas as pd
import pytest
from hybrid_trades_ai.price_action import (
    confirmed_swings, liquidity_sweeps, rejection_candle, structure_breaks,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_pivot_is_not_confirmed_until_right_bars_close():
    candles = frame([
        (10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14),
        (14, 13, 11, 12), (12, 12, 10, 11), (11, 12, 10, 11),
    ])
    high = next(p for p in confirmed_swings(candles, 2, 2) if p.kind == "HIGH")
    assert high.pivot_index == 2
    assert high.confirmation_index == 4


def test_structure_break_uses_previously_confirmed_swing():
    candles = frame([
        (10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14),
        (14, 13, 11, 12), (12, 12, 10, 11), (11, 16, 10, 15.5),
    ])
    events = structure_breaks(candles, 2, 2)
    assert any(e.direction == "BULLISH" and e.broken_at == 5 for e in events)
    assert all(e.confirmation_index < e.broken_at for e in events)


def test_sweep_requires_wick_through_and_close_back_inside():
    candles = frame([
        (10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14),
        (14, 13, 11, 12), (12, 12, 10, 11), (11, 16, 10, 14),
    ])
    events = liquidity_sweeps(candles, 2, 2)
    assert any(e.direction == "BEARISH" and e.swept_at == 5 for e in events)


def test_rejection_candle_directional_shape():
    bullish = pd.Series({"open": 10.8, "high": 11.0, "low": 9.0, "close": 10.9})
    bearish = pd.Series({"open": 10.2, "high": 12.0, "low": 10.0, "close": 10.1})
    assert rejection_candle(bullish, "BULLISH")
    assert rejection_candle(bearish, "BEARISH")


def test_invalid_pivot_parameters_rejected():
    with pytest.raises(ValueError):
        confirmed_swings(frame([(1, 2, 0.5, 1), (1, 2, 0.5, 1)]), 0, 2)
