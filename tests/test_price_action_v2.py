import pandas as pd
import pytest

from hybrid_trades_ai.price_action_v2 import (
    PriceZone,
    atr_displacements,
    breakout_retests,
    support_resistance_zones,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_support_resistance_clusters_confirmed_swings_only():
    candles = frame([
        (10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14),
        (14, 13, 11, 12), (12, 12, 10, 11), (11, 14.8, 10, 13),
        (13, 12, 10, 11), (11, 12, 9, 10), (10, 11, 8, 9),
    ])
    zones = support_resistance_zones(candles, tolerance=0.5, left_bars=1, right_bars=1)
    assert any(zone.touches >= 2 and zone.lower >= 14.5 for zone in zones)
    assert all(zone.last_confirmation_index < len(candles) for zone in zones)


def test_zone_parameters_are_validated():
    candles = frame([(10, 11, 9, 10), (10, 12, 9, 11), (11, 13, 10, 12)])
    with pytest.raises(ValueError):
        support_resistance_zones(candles, tolerance=0)
    with pytest.raises(ValueError):
        support_resistance_zones(candles, tolerance=1, minimum_touches=1)


def test_atr_displacement_detects_large_bullish_body():
    rows = [(100, 101, 99, 100)] * 15
    rows.append((100, 106, 99, 105.8))
    events = atr_displacements(frame(rows), atr_period=14, minimum_body_atr=1.0)
    assert events
    assert events[-1].direction == "BULLISH"
    assert events[-1].bar_index == 15


def test_breakout_retest_requires_a_later_touch_and_hold():
    candles = frame([
        (9.8, 10.0, 9.5, 9.9),
        (9.9, 10.8, 9.8, 10.6),  # breakout
        (10.6, 10.7, 10.0, 10.4),  # retest, closes above zone
    ])
    zone = PriceZone(9.8, 10.0, 9.9, 3, 0, 0)
    events = breakout_retests(candles, [zone], maximum_wait_bars=3)
    assert len(events) == 1
    assert events[0].direction == "BULLISH"
    assert events[0].breakout_index == 1
    assert events[0].retest_index == 2


def test_breakout_without_retest_does_not_create_event():
    candles = frame([
        (9.8, 10.0, 9.5, 9.9),
        (9.9, 10.8, 9.8, 10.6),
        (10.6, 11.2, 10.5, 11.0),
        (11.0, 11.5, 10.8, 11.3),
    ])
    zone = PriceZone(9.8, 10.0, 9.9, 3, 0, 0)
    assert breakout_retests(candles, [zone], maximum_wait_bars=2) == []
