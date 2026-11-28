import pandas as pd
import pytest

from hybrid_trades_ai.price_action_v3 import (
    StructureEvent,
    align_timeframes,
    evaluate_break_follow_through,
    market_structure_state,
    structure_events,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def trending_up():
    # Confirmed pivot highs rise 12 -> 14 -> 16; lows rise 8 -> 10 -> 12.
    return frame([
        (10, 11, 9, 10), (10, 12, 9.5, 11), (11, 11.5, 8, 10),
        (10, 14, 10, 13), (13, 13, 9, 11), (11, 16, 11, 15),
        (15, 15, 10, 12), (12, 14, 11, 13),
    ])


def test_market_structure_identifies_higher_highs_and_higher_lows():
    state = market_structure_state(trending_up(), left_bars=1, right_bars=1)
    assert state.trend == "BULLISH"
    assert state.previous_swing_high == 14
    assert state.latest_swing_high == 16
    assert state.previous_swing_low == 8
    assert state.latest_swing_low == 9


def test_market_structure_excludes_pivot_not_yet_confirmed():
    candles = trending_up()
    state = market_structure_state(candles, left_bars=1, right_bars=1, as_of_index=6)
    # The low at index 6 is not knowable at index 6 itself.
    assert state.latest_swing_low == 9


def test_timeframe_alignment_requires_unanimous_direction():
    bullish = trending_up()
    bearish = frame([
        (14, 15, 14, 14.5), (15, 16, 13, 14), (13, 13.5, 12, 12.5),
        (12.5, 14, 13, 13.5), (13.5, 13.8, 10, 10.5), (10.5, 12.5, 11, 12),
        (12, 12.2, 8, 8.5), (8.5, 10, 9, 9.5),
    ])
    aligned = align_timeframes({"M5": bullish, "M15": bullish}, 1, 1)
    assert aligned.trend == "BULLISH"
    mixed = align_timeframes({"M5": bullish, "M15": bearish}, 1, 1)
    assert mixed.trend == "NEUTRAL"
    assert set(mixed.conflicting_timeframes) == {"M5", "M15"}


def test_break_follow_through_marks_insufficient_future_bars_unconfirmed():
    candles = frame([(100, 101, 99, 100)] * 15 + [(100, 103, 100, 102)])
    event = StructureEvent("BULLISH", "INITIAL_BREAK", 101, 15, 15, 5, "NEUTRAL")
    result = evaluate_break_follow_through(candles, [event], atr_period=14)
    assert result[0].status == "UNCONFIRMED"
    assert result[0].confirmation_index is None


def test_break_follow_through_confirms_only_after_required_closes():
    candles = frame([(100, 101, 99, 100)] * 15 + [
        (100, 103, 100, 102), (102, 104, 101, 103), (103, 105, 102, 104),
    ])
    event = StructureEvent("BULLISH", "BOS", 101, 15, 15, 5, "BULLISH")
    result = evaluate_break_follow_through(
        candles, [event], atr_period=14, confirmation_bars=2,
        minimum_close_distance_atr=0.1,
    )
    assert result[0].status == "CONFIRMED"
    assert result[0].confirmation_index == 17


def test_break_follow_through_flags_return_through_level():
    candles = frame([(100, 101, 99, 100)] * 15 + [
        (100, 103, 100, 102), (102, 103, 99, 100.5), (100.5, 102, 99, 100),
    ])
    event = StructureEvent("BULLISH", "CHOCH", 101, 15, 15, 5, "BEARISH")
    result = evaluate_break_follow_through(
        candles, [event], atr_period=14, confirmation_bars=2,
    )
    assert result[0].status == "FAILED"


def test_follow_through_rejects_invalid_confirmation_settings():
    candles = frame([(100, 101, 99, 100)] * 16)
    with pytest.raises(ValueError):
        evaluate_break_follow_through(candles, [], confirmation_bars=0)



def test_break_against_established_higher_high_higher_low_structure_is_choch():
    candles = frame([
        (10, 11, 9, 10), (10, 12, 9.5, 11), (11, 11.5, 8, 10),
        (10, 14, 10, 13), (13, 13, 9, 11), (11, 16, 11, 15),
        (15, 15, 10, 12), (12, 14, 11, 13), (9, 9.5, 8, 8.5),
    ])
    events = structure_events(candles, left_bars=1, right_bars=1)
    assert any(
        event.kind == "CHOCH" and event.direction == "BEARISH"
        and event.broken_at == 8
        for event in events
    )
