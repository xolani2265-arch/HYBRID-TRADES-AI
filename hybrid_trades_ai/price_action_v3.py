"""Price Action Engine V3: market structure and breakout quality research.

All outputs are descriptive research events. No order execution, trade sizing,
profitability claim or inference of institutional intent is included.
"""
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .indicators import atr, validate_candles
from .price_action import confirmed_swings, structure_breaks

Trend = Literal["BULLISH", "BEARISH", "NEUTRAL"]
BreakKind = Literal["BOS", "CHOCH", "INITIAL_BREAK"]
FollowThroughStatus = Literal["CONFIRMED", "FAILED", "UNCONFIRMED"]


@dataclass(frozen=True)
class MarketStructure:
    trend: Trend
    as_of_index: int
    latest_swing_high: float | None
    previous_swing_high: float | None
    latest_swing_low: float | None
    previous_swing_low: float | None


@dataclass(frozen=True)
class StructureEvent:
    direction: Literal["BULLISH", "BEARISH"]
    kind: BreakKind
    level: float
    broken_at: int
    confirmation_index: int
    source_pivot_index: int
    prior_trend: Trend


@dataclass(frozen=True)
class BreakFollowThrough:
    direction: Literal["BULLISH", "BEARISH"]
    status: FollowThroughStatus
    broken_at: int
    confirmation_index: int | None
    level: float
    close_at_evaluation: float | None
    close_distance_atr: float | None


@dataclass(frozen=True)
class TimeframeAlignment:
    trend: Trend
    aligned_timeframes: tuple[str, ...]
    conflicting_timeframes: tuple[str, ...]
    neutral_timeframes: tuple[str, ...]


def market_structure_state(
    candles: pd.DataFrame,
    left_bars: int = 2,
    right_bars: int = 2,
    as_of_index: int | None = None,
) -> MarketStructure:
    """Classify trend from the last two confirmed highs and lows at a bar.

    The requested as_of_index is the latest bar whose close is available.
    Pivots with confirmation_index >= as_of_index are excluded to avoid
    using a pivot that only becomes confirmed on the evaluation bar.
    """
    validate_candles(candles, left_bars + right_bars + 2)
    if left_bars < 1 or right_bars < 1:
        raise ValueError("left_bars and right_bars must be positive")
    end = len(candles) - 1 if as_of_index is None else as_of_index
    if end < 0 or end >= len(candles):
        raise ValueError("as_of_index is outside the candle data")
    swings = [
        swing for swing in confirmed_swings(candles, left_bars, right_bars)
        if swing.confirmation_index < end
    ]
    highs = sorted(
        (s for s in swings if s.kind == "HIGH"),
        key=lambda point: point.pivot_index,
    )
    lows = sorted(
        (s for s in swings if s.kind == "LOW"),
        key=lambda point: point.pivot_index,
    )
    last_highs = highs[-2:]
    last_lows = lows[-2:]
    high_up = len(last_highs) == 2 and last_highs[-1].price > last_highs[-2].price
    high_down = len(last_highs) == 2 and last_highs[-1].price < last_highs[-2].price
    low_up = len(last_lows) == 2 and last_lows[-1].price > last_lows[-2].price
    low_down = len(last_lows) == 2 and last_lows[-1].price < last_lows[-2].price

    trend: Trend = "NEUTRAL"
    if high_up and low_up:
        trend = "BULLISH"
    elif high_down and low_down:
        trend = "BEARISH"
    return MarketStructure(
        trend=trend,
        as_of_index=end,
        latest_swing_high=last_highs[-1].price if last_highs else None,
        previous_swing_high=last_highs[-2].price if len(last_highs) == 2 else None,
        latest_swing_low=last_lows[-1].price if last_lows else None,
        previous_swing_low=last_lows[-2].price if len(last_lows) == 2 else None,
    )


def structure_events(
    candles: pd.DataFrame,
    left_bars: int = 2,
    right_bars: int = 2,
) -> list[StructureEvent]:
    """Label confirmed swing breaks as BOS, CHoCH or initial structure breaks."""
    validate_candles(candles, left_bars + right_bars + 2)
    raw_breaks = structure_breaks(candles, left_bars, right_bars)
    events = []
    for event in raw_breaks:
        state = market_structure_state(
            candles, left_bars, right_bars, as_of_index=event.broken_at
        )
        if state.trend == "NEUTRAL":
            kind: BreakKind = "INITIAL_BREAK"
        elif state.trend == event.direction:
            kind = "BOS"
        else:
            kind = "CHOCH"
        events.append(
            StructureEvent(
                direction=event.direction,
                kind=kind,
                level=event.level,
                broken_at=event.broken_at,
                confirmation_index=event.broken_at,
                source_pivot_index=event.source_pivot_index,
                prior_trend=state.trend,
            )
        )
    return events


def evaluate_break_follow_through(
    candles: pd.DataFrame,
    events: list[StructureEvent],
    atr_period: int = 14,
    confirmation_bars: int = 2,
    minimum_close_distance_atr: float = 0.1,
) -> list[BreakFollowThrough]:
    """Evaluate future closes after a break; timestamps confirmation honestly.

    CONFIRMED requires every confirmation close to remain beyond the broken
    level and the final close to clear it by minimum_close_distance_atr.
    FAILED means at least one close returned to/through the broken level.
    UNCONFIRMED means the supplied data does not yet contain all required bars.
    """
    if atr_period < 1 or confirmation_bars < 1:
        raise ValueError("atr_period and confirmation_bars must be positive")
    if minimum_close_distance_atr < 0:
        raise ValueError("minimum_close_distance_atr cannot be negative")
    validate_candles(candles, atr_period + 1)
    atr_values = atr(candles, atr_period)
    results = []
    for event in events:
        start = event.broken_at + 1
        stop = event.broken_at + confirmation_bars
        if event.broken_at < 0 or event.broken_at >= len(candles):
            raise ValueError("event broken_at is outside candle data")
        if stop >= len(candles):
            results.append(
                BreakFollowThrough(
                    event.direction, "UNCONFIRMED", event.broken_at, None,
                    event.level, None, None,
                )
            )
            continue
        closes = candles["close"].iloc[start:stop + 1].astype(float)
        atr_at_break = float(atr_values.iloc[event.broken_at]) if pd.notna(
            atr_values.iloc[event.broken_at]
        ) else 0.0
        final_close = float(closes.iloc[-1])
        held = (
            bool((closes > event.level).all())
            if event.direction == "BULLISH"
            else bool((closes < event.level).all())
        )
        distance = (
            (final_close - event.level) / atr_at_break
            if event.direction == "BULLISH" and atr_at_break > 0
            else (event.level - final_close) / atr_at_break
            if atr_at_break > 0
            else 0.0
        )
        confirmed = held and distance >= minimum_close_distance_atr
        results.append(
            BreakFollowThrough(
                direction=event.direction,
                status="CONFIRMED" if confirmed else "FAILED",
                broken_at=event.broken_at,
                confirmation_index=stop,
                level=event.level,
                close_at_evaluation=final_close,
                close_distance_atr=distance,
            )
        )
    return results


def align_timeframes(
    candles_by_timeframe: dict[str, pd.DataFrame],
    left_bars: int = 2,
    right_bars: int = 2,
) -> TimeframeAlignment:
    """Summarize timeframe agreement; only unanimous directional sets align."""
    if not candles_by_timeframe:
        raise ValueError("at least one timeframe is required")
    states = {
        timeframe: market_structure_state(data, left_bars, right_bars).trend
        for timeframe, data in candles_by_timeframe.items()
    }
    bullish = tuple(name for name, state in states.items() if state == "BULLISH")
    bearish = tuple(name for name, state in states.items() if state == "BEARISH")
    neutral = tuple(name for name, state in states.items() if state == "NEUTRAL")
    if bullish and not bearish and not neutral:
        trend: Trend = "BULLISH"
    elif bearish and not bullish and not neutral:
        trend = "BEARISH"
    else:
        trend = "NEUTRAL"
    aligned = bullish if trend == "BULLISH" else bearish if trend == "BEARISH" else ()
    if trend == "BULLISH":
        conflicting = bearish
    elif trend == "BEARISH":
        conflicting = bullish
    elif bullish and bearish:
        conflicting = bullish + bearish
    else:
        conflicting = ()
    return TimeframeAlignment(trend, aligned, conflicting, neutral)
