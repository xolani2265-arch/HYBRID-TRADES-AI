import pandas as pd
import pytest

from hybrid_trades_ai.price_action_backtest import (
    BacktestConfig,
    BreakoutRetestSignal,
    backtest_breakout_retests,
    detect_breakout_retest_signals,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_detector_waits_for_confirmed_pivot_and_later_retest():
    # Pivot high at index 2 confirms at index 4; breakout at 5; retest at 6.
    rows = [
        (10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14),
        (14, 13, 11, 12), (12, 12, 10, 11), (14, 16, 13, 15.5),
        (15.5, 15.7, 14.8, 15.2),
    ] + [(15.2, 15.5, 15.0, 15.3)] * 20
    signals = detect_breakout_retest_signals(
        frame(rows), BacktestConfig(atr_period=3, left_bars=2, right_bars=2)
    )
    assert any(s.direction == "BULLISH" and s.breakout_index == 5
               and s.retest_index == 6 for s in signals)

        
def test_backtest_enters_next_open_and_deducts_explicit_costs():
    candles = frame([
        (10, 11, 9, 10), (10, 11, 9, 10), (10, 11, 9, 10),
        (10, 11, 9, 10), (10, 11, 9, 10), (10, 11, 9, 10),
        (10, 11, 9, 10), (10, 11, 9, 10), (10, 11, 9, 10),
        (10, 11, 9, 10), (10, 11, 9, 10), (10, 11, 9, 10),
        (10, 11, 9, 10), (10, 11, 9, 10), (10, 11, 9, 10),
    ])
    candles = candles.astype(float)

    signal = BreakoutRetestSignal("BULLISH", 10, 10, 12, 2, 1.0, 9.6)
    # Entry next bar at 10; target 11; this bar reaches target.
    candles.loc[13, ["open", "high", "low", "close"]] = [10, 11.2, 9.8, 11]
    cfg = BacktestConfig(target_r=1.0, spread_price=0.1,
                         slippage_per_side_price=0.02,
                         commission_round_trip_price=0.03)
    result = backtest_breakout_retests(candles, [signal], cfg)
    assert result.trade_count == 1
    trade = result.trades[0]
    assert trade.entry_index == 13
    assert trade.exit_reason == "TARGET"
    assert trade.gross_pnl_price == pytest.approx(0.5)
    assert trade.total_cost_price == pytest.approx(0.17)
    assert trade.net_pnl_price == pytest.approx(0.33)


def test_same_bar_stop_and_target_uses_conservative_stop_first():
    candles = frame([(10, 11, 9, 10)] * 15)
    signal = BreakoutRetestSignal("BULLISH", 10, 10, 12, 2, 1.0, 9.5)
    candles.loc[13, ["open", "high", "low", "close"]] = [10, 12, 9, 10]
    result = backtest_breakout_retests(candles, [signal],
                                       BacktestConfig(target_r=1.0))
    assert result.trades[0].exit_reason == "STOP"


def test_no_future_entry_or_invalid_risk_is_counted_as_skipped():
    candles = frame([(10, 11, 9, 10)] * 15)
    last_signal = BreakoutRetestSignal("BULLISH", 10, 12, 14, 2, 1.0, 9.5)
    invalid_signal = BreakoutRetestSignal("BULLISH", 10, 10, 12, 2, 1.0, 11.0)
    result = backtest_breakout_retests(
        candles, [last_signal, invalid_signal], BacktestConfig()
    )
    assert result.trade_count == 0
    assert result.skipped_signals == 2


def test_cost_parameters_must_be_non_negative_and_finite():
    with pytest.raises(ValueError):
        BacktestConfig(spread_price=-0.1)
    with pytest.raises(ValueError):
        BacktestConfig(commission_round_trip_price=float("nan"))
