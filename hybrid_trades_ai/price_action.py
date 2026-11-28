"""Objective Price Action primitives; research-only and free of order execution.

Swing points are timestamped at the bar where they become knowable. A pivot is
never exposed before its right-hand confirmation bars close.
"""
from dataclasses import dataclass
from typing import Literal
import pandas as pd
from .indicators import validate_candles


@dataclass(frozen=True)
class SwingPoint:
    kind: Literal["HIGH", "LOW"]
    price: float
    pivot_index: int
    confirmation_index: int


@dataclass(frozen=True)
class StructureBreak:
    direction: Literal["BULLISH", "BEARISH"]
    level: float
    broken_at: int
    source_pivot_index: int
    confirmation_index: int


@dataclass(frozen=True)
class LiquiditySweep:
    direction: Literal["BULLISH", "BEARISH"]
    level: float
    swept_at: int
    source_pivot_index: int


def confirmed_swings(candles: pd.DataFrame, left_bars: int = 2,
                     right_bars: int = 2) -> list[SwingPoint]:
    """Return pivots only at their confirmation bar; ties are not pivots."""
    if left_bars < 1 or right_bars < 1:
        raise ValueError("left_bars and right_bars must be positive")
    validate_candles(candles, left_bars + right_bars + 1)
    highs = candles["high"].astype(float).reset_index(drop=True)
    lows = candles["low"].astype(float).reset_index(drop=True)
    result = []
    for pivot in range(left_bars, len(candles) - right_bars):
        start, end = pivot - left_bars, pivot + right_bars + 1
        hw, lw = highs.iloc[start:end], lows.iloc[start:end]
        high, low = float(highs.iloc[pivot]), float(lows.iloc[pivot])
        if high == float(hw.max()) and int((hw == high).sum()) == 1:
            result.append(SwingPoint("HIGH", high, pivot, pivot + right_bars))
        if low == float(lw.min()) and int((lw == low).sum()) == 1:
            result.append(SwingPoint("LOW", low, pivot, pivot + right_bars))
    return sorted(result, key=lambda p: (p.confirmation_index, p.pivot_index))


def structure_breaks(candles: pd.DataFrame, left_bars: int = 2,
                     right_bars: int = 2) -> list[StructureBreak]:
    """Detect first completed close through each already-confirmed swing."""
    validate_candles(candles, left_bars + right_bars + 2)
    swings = confirmed_swings(candles, left_bars, right_bars)
    events, used = [], set()
    for bar in range(len(candles)):
        close = float(candles["close"].iloc[bar])
        for swing in swings:
            key = (swing.kind, swing.pivot_index)
            if swing.confirmation_index >= bar or key in used:
                continue
            direction = None
            if swing.kind == "HIGH" and close > swing.price:
                direction = "BULLISH"
            elif swing.kind == "LOW" and close < swing.price:
                direction = "BEARISH"
            if direction:
                events.append(StructureBreak(direction, swing.price, bar,
                                              swing.pivot_index,
                                              swing.confirmation_index))
                used.add(key)
    return events


def liquidity_sweeps(candles: pd.DataFrame, left_bars: int = 2,
                     right_bars: int = 2) -> list[LiquiditySweep]:
    """Detect wick beyond a confirmed swing followed by a close back inside."""
    validate_candles(candles, left_bars + right_bars + 2)
    swings = confirmed_swings(candles, left_bars, right_bars)
    events, used = [], set()
    for bar in range(len(candles)):
        high = float(candles["high"].iloc[bar])
        low = float(candles["low"].iloc[bar])
        close = float(candles["close"].iloc[bar])
        for swing in swings:
            key = (swing.kind, swing.pivot_index)
            if swing.confirmation_index >= bar or key in used:
                continue
            direction = None
            if swing.kind == "HIGH" and high > swing.price and close < swing.price:
                direction = "BEARISH"
            elif swing.kind == "LOW" and low < swing.price and close > swing.price:
                direction = "BULLISH"
            if direction:
                events.append(LiquiditySweep(direction, swing.price, bar,
                                             swing.pivot_index))
                used.add(key)
    return events


def rejection_candle(candle: pd.Series, direction: Literal["BULLISH", "BEARISH"],
                     minimum_wick_to_body: float = 2.0,
                     minimum_close_location: float = 0.65) -> bool:
    """Classify rejection shape; caller must supply a pre-defined level context."""
    if minimum_wick_to_body <= 0 or not 0.5 <= minimum_close_location <= 1:
        raise ValueError("invalid rejection thresholds")
    o, h, l, c = (float(candle[k]) for k in ("open", "high", "low", "close"))
    if h < l or not l <= min(o, c) <= max(o, c) <= h:
        return False
    candle_range = h - l
    if candle_range <= 0:
        return False
    body = max(abs(c - o), candle_range * 0.01)
    if direction == "BULLISH":
        wick, close_location = min(o, c) - l, (c - l) / candle_range
    else:
        wick, close_location = h - max(o, c), (h - c) / candle_range
    return wick / body >= minimum_wick_to_body and close_location >= minimum_close_location
