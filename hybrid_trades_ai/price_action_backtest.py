"""V9 causal breakout/retest research backtester.

Research-only. Signals use confirmed pivots and completed candles. Entries are
simulated at the next candle open; ambiguous stop/target bars resolve stop-first.
Costs are explicit price-unit assumptions, not broker execution guarantees.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .indicators import atr, validate_candles
from .price_action import confirmed_swings

Direction = Literal["BULLISH", "BEARISH"]
ExitReason = Literal["STOP", "TARGET", "END_OF_DATA"]


@dataclass(frozen=True)
class BreakoutRetestSignal:
    direction: Direction
    level: float
    breakout_index: int
    retest_index: int
    source_pivot_index: int
    atr_at_retest: float
    stop_reference: float


@dataclass(frozen=True)
class BacktestConfig:
    left_bars: int = 2
    right_bars: int = 2
    atr_period: int = 14
    retest_tolerance_atr: float = 0.10
    stop_buffer_atr: float = 0.10
    target_r: float = 2.0
    maximum_wait_bars: int = 5
    spread_price: float = 0.0
    slippage_per_side_price: float = 0.0
    commission_round_trip_price: float = 0.0

    def __post_init__(self) -> None:
        if self.left_bars < 1 or self.right_bars < 1:
            raise ValueError("pivot bars must be positive")
        if self.atr_period < 1 or self.maximum_wait_bars < 1:
            raise ValueError("ATR period and maximum wait must be positive")
        if self.retest_tolerance_atr < 0 or self.stop_buffer_atr < 0:
            raise ValueError("ATR buffers cannot be negative")
        if self.target_r <= 0:
            raise ValueError("target_r must be positive")
        for name in ("spread_price", "slippage_per_side_price",
                     "commission_round_trip_price"):
            value = getattr(self, name)
            if value < 0 or not pd.notna(value) or value == float("inf"):
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class BacktestTrade:
    direction: Direction
    signal_index: int
    entry_index: int
    exit_index: int
    entry_price: float
    exit_price: float
    stop_price: float
    target_price: float
    exit_reason: ExitReason
    gross_pnl_price: float
    total_cost_price: float
    net_pnl_price: float
    initial_risk_price: float
    r_multiple: float


@dataclass(frozen=True)
class BacktestSummary:
    trades: tuple[BacktestTrade, ...]
    trade_count: int
    win_rate: float
    expectancy_r: float
    profit_factor: float
    max_drawdown_r: float
    net_pnl_price: float
    skipped_signals: int


def detect_breakout_retest_signals(
    candles: pd.DataFrame,
    config: BacktestConfig | None = None,
) -> list[BreakoutRetestSignal]:
    """Detect close-break then later retest using only pivots known at each bar."""
    cfg = config or BacktestConfig()
    validate_candles(candles, max(cfg.atr_period + 1, cfg.left_bars + cfg.right_bars + 2))
    data = candles.reset_index(drop=True)
    atr_values = atr(data, cfg.atr_period)
    swings = confirmed_swings(data, cfg.left_bars, cfg.right_bars)
    pending: list[dict] = []
    used: set[tuple[str, int]] = set()
    signals: list[BreakoutRetestSignal] = []

    for index in range(len(data)):
        high = float(data["high"].iloc[index])
        low = float(data["low"].iloc[index])
        opening = float(data["open"].iloc[index])
        close = float(data["close"].iloc[index])
        atr_now = float(atr_values.iloc[index]) if pd.notna(atr_values.iloc[index]) else 0.0

        remaining = []
        for item in pending:
            age = index - item["breakout_index"]
            if age > cfg.maximum_wait_bars:
                continue
            tolerance = item["atr_at_breakout"] * cfg.retest_tolerance_atr
            level = item["level"]
            if item["direction"] == "BULLISH":
                touched = low <= level + tolerance and high >= level - tolerance
                held = close > level
                stop_reference = low
            else:
                touched = high >= level - tolerance and low <= level + tolerance
                held = close < level
                stop_reference = high
            if age >= 1 and touched:
                if held and atr_now > 0:
                    signals.append(BreakoutRetestSignal(
                        item["direction"], level, item["breakout_index"], index,
                        item["source_pivot_index"], atr_now, stop_reference,
                    ))
                # First retest ends this setup, whether held or rejected.
                continue
            remaining.append(item)
        pending = remaining

        # Only pivots confirmed strictly before this completed candle are usable.
        for swing in swings:
            key = (swing.kind, swing.pivot_index)
            if key in used or swing.confirmation_index >= index:
                continue
            direction = None
            if swing.kind == "HIGH" and opening <= swing.price and close > swing.price:
                direction = "BULLISH"
            elif swing.kind == "LOW" and opening >= swing.price and close < swing.price:
                direction = "BEARISH"
            if direction and atr_now > 0:
                pending.append({
                    "direction": direction,
                    "level": swing.price,
                    "breakout_index": index,
                    "source_pivot_index": swing.pivot_index,
                    "atr_at_breakout": atr_now,
                })
                used.add(key)

    return sorted(signals, key=lambda signal: (signal.retest_index, signal.source_pivot_index))


def backtest_breakout_retests(
    candles: pd.DataFrame,
    signals: list[BreakoutRetestSignal] | None = None,
    config: BacktestConfig | None = None,
) -> BacktestSummary:
    """Simulate one position at a time with next-open entry and conservative fills.

    Costs are deducted in price units: one full spread per round trip, two
    one-way slippage allowances, and the configured round-trip commission.
    If stop and target are both touched within one OHLC bar, stop is assumed first.
    """
    cfg = config or BacktestConfig()
    validate_candles(candles, 2)
    data = candles.reset_index(drop=True)
    candidates = detect_breakout_retest_signals(data, cfg) if signals is None else list(signals)
    candidates.sort(key=lambda signal: signal.retest_index)

    trades: list[BacktestTrade] = []
    skipped = 0
    next_available_index = 0
    total_cost = cfg.spread_price + 2 * cfg.slippage_per_side_price + cfg.commission_round_trip_price

    for signal in candidates:
        entry_index = signal.retest_index + 1
        if entry_index >= len(data) or entry_index < next_available_index:
            skipped += 1
            continue
        entry = float(data["open"].iloc[entry_index])
        if signal.direction == "BULLISH":
            stop = signal.stop_reference - signal.atr_at_retest * cfg.stop_buffer_atr
            risk = entry - stop
            if risk <= 0:
                skipped += 1
                continue
            target = entry + risk * cfg.target_r
        else:
            stop = signal.stop_reference + signal.atr_at_retest * cfg.stop_buffer_atr
            risk = stop - entry
            if risk <= 0:
                skipped += 1
                continue
            target = entry - risk * cfg.target_r

        exit_index = len(data) - 1
        exit_price = float(data["close"].iloc[-1])
        reason: ExitReason = "END_OF_DATA"
        for bar_index in range(entry_index, len(data)):
            bar_high = float(data["high"].iloc[bar_index])
            bar_low = float(data["low"].iloc[bar_index])
            if signal.direction == "BULLISH":
                stop_hit, target_hit = bar_low <= stop, bar_high >= target
            else:
                stop_hit, target_hit = bar_high >= stop, bar_low <= target
            if stop_hit:
                exit_index, exit_price, reason = bar_index, stop, "STOP"
                break
            if target_hit:
                exit_index, exit_price, reason = bar_index, target, "TARGET"
                break

        direction_sign = 1.0 if signal.direction == "BULLISH" else -1.0
        gross = direction_sign * (exit_price - entry)
        net = gross - total_cost
        trades.append(BacktestTrade(
            direction=signal.direction,
            signal_index=signal.retest_index,
            entry_index=entry_index,
            exit_index=exit_index,
            entry_price=entry,
            exit_price=exit_price,
            stop_price=stop,
            target_price=target,
            exit_reason=reason,
            gross_pnl_price=gross,
            total_cost_price=total_cost,
            net_pnl_price=net,
            initial_risk_price=risk,
            r_multiple=net / risk,
        ))
        next_available_index = exit_index + 1

    r_values = [trade.r_multiple for trade in trades]
    wins = [value for value in r_values if value > 0]
    losses = [-value for value in r_values if value < 0]
    gross_wins, gross_losses = sum(wins), sum(losses)
    equity = peak = max_drawdown = 0.0
    for value in r_values:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    count = len(trades)
    return BacktestSummary(
        trades=tuple(trades),
        trade_count=count,
        win_rate=len(wins) / count if count else 0.0,
        expectancy_r=sum(r_values) / count if count else 0.0,
        profit_factor=(gross_wins / gross_losses if gross_losses else
                       float("inf") if gross_wins else 0.0),
        max_drawdown_r=max_drawdown,
        net_pnl_price=sum(trade.net_pnl_price for trade in trades),
        skipped_signals=skipped,
    )
