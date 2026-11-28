import pandas as pd
import pytest

from hybrid_trades_ai.ict_smc import (
    evaluate_gap, fair_value_gaps, liquidity_pools, order_blocks,
    ote_zone, sweep_pools,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_bullish_and_bearish_fvg_only_known_after_third_candle_closes():
    candles = frame([
        (10, 11, 9, 10), (11, 12, 10, 11), (13, 14, 12, 13),
        (13, 14, 11, 12), (9, 10, 8, 9),
    ])
    bullish = fair_value_gaps(candles, as_of_index=1)
    assert bullish == []
    gaps = fair_value_gaps(candles, as_of_index=4)
    assert [(g.direction, g.lower, g.upper, g.created_index) for g in gaps] == [
        ("BULLISH", 11, 12, 2),
        ("BEARISH", 10, 12, 4),
    ]


def test_gap_fill_state_tracks_partial_fill_and_invalidation():
    candles = frame([
        (10, 11, 9, 10), (11, 12, 10, 11), (13, 14, 12, 13),
        (13, 13.5, 11.5, 12.5), (12, 12.5, 10.5, 11),
    ])
    gap = fair_value_gaps(candles)[0]
    partial = evaluate_gap(candles, gap, as_of_index=3)
    assert partial.status == "PARTIALLY_FILLED"
    assert partial.first_touch_index == 3
    invalid = evaluate_gap(candles, gap, as_of_index=4)
    assert invalid.status == "INVALIDATED"


def test_gap_requires_valid_minimum_size_and_existing_formation():
    candles = frame([(10, 11, 9, 10)] * 4)
    with pytest.raises(ValueError):
        fair_value_gaps(candles, minimum_gap=-1)


def test_equal_high_pool_needs_multiple_confirmed_swings():
    candles = frame([
        (10, 12, 9, 10), (10, 11, 9.5, 10), (10, 12, 9, 10),
        (10, 11, 9.5, 10), (10, 12, 9, 10), (10, 11, 9.5, 10),
        (10, 10.5, 9.5, 10),
    ])
    pools = liquidity_pools(candles, tolerance=0.1, left_bars=1,
                            right_bars=1, as_of_index=6)
    highs = [p for p in pools if p.kind == "HIGH"]
    assert len(highs) == 1
    assert highs[0].touches == 2
    assert highs[0].midpoint == 12


def test_pool_sweep_requires_prior_confirmation_and_close_back_inside():
    candles = frame([
        (10, 12, 9, 10), (10, 11, 9.5, 10), (10, 12.5, 9, 11),
        (10, 11, 9, 10),
    ])
    from hybrid_trades_ai.ict_smc import LiquidityPool
    pool = LiquidityPool("HIGH", 12, 12, 12, 2, (0, 2), 3)
    assert sweep_pools(candles, [pool], as_of_index=3) == []
    confirmed_pool = LiquidityPool("HIGH", 12, 12, 12, 2, (0, 2), 1)
    sweeps = sweep_pools(candles, [confirmed_pool], as_of_index=3)
    assert len(sweeps) == 1
    assert sweeps[0].direction == "BEARISH"
    assert sweeps[0].swept_at == 2


def test_ote_zone_calculates_bullish_and_bearish_retracements():
    bull = ote_zone(100, 200, "BULLISH", 10, 20)
    bear = ote_zone(100, 200, "BEARISH", 10, 20)
    assert bull.lower == pytest.approx(121)
    assert bull.upper == pytest.approx(138)
    assert bear.lower == pytest.approx(162)
    assert bear.upper == pytest.approx(179)


def test_ote_rejects_bad_anchors_and_ratios():
    with pytest.raises(ValueError):
        ote_zone(200, 100, "BULLISH", 1, 2)
    with pytest.raises(ValueError):
        ote_zone(100, 200, "BULLISH", 1, 2, 0.8, 0.7)


def test_order_block_requires_displacement_and_structure_break():
    rows = [(100, 101, 99, 100)] * 15
    rows += [
        (100, 101, 98, 99), (99, 100, 98, 99),
        (99, 100, 98, 99), (99, 105, 98, 104),
        (104, 106, 103, 105), (105, 106, 104, 105),
    ]
    candles = frame(rows)
    # The routine must not invent a block when the source displacement does not qualify.
    assert order_blocks(candles, atr_period=3, minimum_body_atr=10,
                        left_bars=1, right_bars=1) == []


def test_order_block_is_last_opposing_candle_before_confirmed_displacement():
    rows = [
        (100, 101, 99, 100),
        (100, 102, 99.5, 101.5),
        (101, 101.5, 99, 100),
        (100, 101, 98, 99),
        (99, 100, 98.5, 99),
        (99, 100, 98.5, 99),
        (99, 100, 98.5, 98.8),
        (99, 105, 99, 104),
        (104, 105, 103, 104),
    ]
    candles = frame(rows)
    blocks = order_blocks(
        candles, atr_period=3, minimum_body_atr=1.0,
        left_bars=1, right_bars=1, search_back_bars=5,
    )
    assert len(blocks) == 1
    assert blocks[0].direction == "BULLISH"
    assert blocks[0].source_candle_index == 6
    assert blocks[0].displacement_index == 7
    assert blocks[0].lower == 98.5
    assert blocks[0].upper == 100
    assert order_blocks(
        candles, atr_period=3, minimum_body_atr=1.0,
        left_bars=1, right_bars=1, search_back_bars=5, as_of_index=6,
    ) == []
