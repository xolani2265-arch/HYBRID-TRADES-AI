"""Objective ICT/SMC-inspired price structures; research-only.

These functions describe observable OHLC patterns. They do not infer
institutional intent, order flow, resting stops, or predictive edge.
All event indices refer to completed candles. Use as_of_index in replay
and backtests so no event is exposed before it is knowable.
"""
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .indicators import atr, validate_candles
from .price_action import confirmed_swings, structure_breaks

Direction = Literal["BULLISH", "BEARISH"]
PoolKind = Literal["HIGH", "LOW"]


@dataclass(frozen=True)
class FairValueGap:
    direction: Direction
    lower: float
    upper: float
    created_index: int
    first_candle_index: int

    @property
    def midpoint(self) -> float:
        return (self.lower + self.upper) / 2.0


@dataclass(frozen=True)
class GapState:
    gap: FairValueGap
    status: Literal["OPEN", "PARTIALLY_FILLED", "FILLED", "INVALIDATED"]
    filled_fraction: float
    as_of_index: int
    first_touch_index: int | None


@dataclass(frozen=True)
class LiquidityPool:
    kind: PoolKind
    lower: float
    upper: float
    midpoint: float
    touches: int
    pivot_indices: tuple[int, ...]
    confirmed_at: int


@dataclass(frozen=True)
class PoolSweep:
    direction: Direction
    pool: LiquidityPool
    swept_at: int


@dataclass(frozen=True)
class OrderBlock:
    direction: Direction
    lower: float
    upper: float
    source_candle_index: int
    displacement_index: int
    structure_level: float
    invalidation_price: float


@dataclass(frozen=True)
class OTEZone:
    direction: Direction
    swing_low: float
    swing_high: float
    lower: float
    upper: float
    shallow_ratio: float
    deep_ratio: float
    impulse_start_index: int
    impulse_end_index: int


def _as_of(candles: pd.DataFrame, as_of_index: int | None) -> int:
    end = len(candles) - 1 if as_of_index is None else as_of_index
    if not isinstance(end, int) or end < 0 or end >= len(candles):
        raise ValueError("as_of_index is outside candle data")
    return end


def fair_value_gaps(
    candles: pd.DataFrame,
    minimum_gap: float = 0.0,
    as_of_index: int | None = None,
) -> list[FairValueGap]:
    """Find three-candle non-overlap gaps, knowable only at candle three close."""
    if minimum_gap < 0:
        raise ValueError("minimum_gap cannot be negative")
    validate_candles(candles, 3)
    end = _as_of(candles, as_of_index)
    result = []
    for i in range(2, end + 1):
        first_high = float(candles["high"].iloc[i - 2])
        first_low = float(candles["low"].iloc[i - 2])
        third_high = float(candles["high"].iloc[i])
        third_low = float(candles["low"].iloc[i])
        if first_high < third_low and third_low - first_high >= minimum_gap:
            result.append(FairValueGap("BULLISH", first_high, third_low, i, i - 2))
        elif first_low > third_high and first_low - third_high >= minimum_gap:
            result.append(FairValueGap("BEARISH", third_high, first_low, i, i - 2))
    return result


def evaluate_gap(
    candles: pd.DataFrame,
    gap: FairValueGap,
    as_of_index: int | None = None,
) -> GapState:
    """Measure later wick penetration; a wick through the far edge invalidates."""
    validate_candles(candles, 1)
    end = _as_of(candles, as_of_index)
    if gap.created_index < 2 or gap.created_index > end:
        raise ValueError("gap must have formed on or before as_of_index")
    filled = 0.0
    first_touch = None
    status = "OPEN"
    width = gap.upper - gap.lower
    for i in range(gap.created_index + 1, end + 1):
        high, low, close = (float(candles[k].iloc[i]) for k in ("high", "low", "close"))
        overlap = max(0.0, min(high, gap.upper) - max(low, gap.lower))
        if overlap > 0:
            if first_touch is None:
                first_touch = i
            penetration = (
                (gap.upper - max(low, gap.lower)) / width
                if gap.direction == "BULLISH"
                else (min(high, gap.upper) - gap.lower) / width
            )
            filled = max(filled, min(1.0, penetration))
            status = "FILLED" if filled >= 1.0 else "PARTIALLY_FILLED"
        # Invalidation takes precedence over FILLED when the same candle
        # traverses the entire gap and wicks beyond its far boundary.
        if (gap.direction == "BULLISH" and low < gap.lower) or (
            gap.direction == "BEARISH" and high > gap.upper
        ):
            status = "INVALIDATED"
            break
    return GapState(gap, status, filled, end, first_touch)


def liquidity_pools(
    candles: pd.DataFrame,
    tolerance: float,
    left_bars: int = 2,
    right_bars: int = 2,
    minimum_touches: int = 2,
    as_of_index: int | None = None,
) -> list[LiquidityPool]:
    """Cluster confirmed swing highs/lows into equal-level price areas."""
    if tolerance <= 0 or minimum_touches < 2:
        raise ValueError("tolerance must be positive and minimum_touches at least 2")
    validate_candles(candles, left_bars + right_bars + 1)
    end = _as_of(candles, as_of_index)
    swings = [
        s for s in confirmed_swings(candles.iloc[:end + 1], left_bars, right_bars)
        if s.confirmation_index < end
    ]
    pools = []
    for kind in ("HIGH", "LOW"):
        points = sorted(
            (s for s in swings if s.kind == kind),
            key=lambda s: s.price,
        )
        clusters: list[list] = []
        for point in points:
            if not clusters or point.price - clusters[-1][0].price > tolerance:
                clusters.append([point])
            else:
                clusters[-1].append(point)
        for cluster in clusters:
            if len(cluster) < minimum_touches:
                continue
            prices = [p.price for p in cluster]
            pools.append(LiquidityPool(
                kind, min(prices), max(prices), sum(prices) / len(prices),
                len(cluster), tuple(sorted(p.pivot_index for p in cluster)),
                max(p.confirmation_index for p in cluster),
            ))
    return sorted(pools, key=lambda p: (p.confirmed_at, p.kind, p.midpoint))


def sweep_pools(
    candles: pd.DataFrame,
    pools: list[LiquidityPool],
    as_of_index: int | None = None,
) -> list[PoolSweep]:
    """Detect a wick beyond a previously confirmed pool closing back inside."""
    validate_candles(candles, 1)
    end = _as_of(candles, as_of_index)
    events = []
    used: set[tuple] = set()
    for i in range(end + 1):
        high, low, close = (float(candles[k].iloc[i]) for k in ("high", "low", "close"))
        for pool in pools:
            key = (pool.kind, pool.pivot_indices)
            if pool.confirmed_at >= i or key in used:
                continue
            if pool.kind == "HIGH" and high > pool.upper and close < pool.lower:
                events.append(PoolSweep("BEARISH", pool, i))
                used.add(key)
            elif pool.kind == "LOW" and low < pool.lower and close > pool.upper:
                events.append(PoolSweep("BULLISH", pool, i))
                used.add(key)
    return events


def order_blocks(
    candles: pd.DataFrame,
    atr_period: int = 14,
    minimum_body_atr: float = 1.0,
    left_bars: int = 2,
    right_bars: int = 2,
    search_back_bars: int = 5,
    as_of_index: int | None = None,
) -> list[OrderBlock]:
    """Find last opposing candle before ATR displacement closing through a confirmed swing.

    Bullish block = last bearish candle before bullish displacement; bearish
    block = last bullish candle before bearish displacement. Bounds use the
    source candle's full high-low range. This is a reproducible proxy, not
    proof of institutional orders or an automatically valid entry zone.
    """
    if atr_period < 1 or minimum_body_atr <= 0 or search_back_bars < 1:
        raise ValueError("invalid order-block settings")
    validate_candles(candles, max(atr_period + 1, left_bars + right_bars + 2))
    end = _as_of(candles, as_of_index)
    data = candles.iloc[:end + 1]
    atr_values = atr(data, atr_period)
    breaks = structure_breaks(data, left_bars, right_bars)
    result = []
    for event in breaks:
        i = event.broken_at
        if i > end or pd.isna(atr_values.iloc[i]) or float(atr_values.iloc[i]) <= 0:
            continue
        o, c = float(data["open"].iloc[i]), float(data["close"].iloc[i])
        body_atr = abs(c - o) / float(atr_values.iloc[i])
        aligned = (event.direction == "BULLISH" and c > o) or (
            event.direction == "BEARISH" and c < o
        )
        if not aligned or body_atr < minimum_body_atr:
            continue
        opposing = [
            j for j in range(max(0, i - search_back_bars), i)
            if (float(data["close"].iloc[j]) < float(data["open"].iloc[j])
                if event.direction == "BULLISH"
                else float(data["close"].iloc[j]) > float(data["open"].iloc[j]))
        ]
        if not opposing:
            continue
        j = opposing[-1]
        lower, upper = float(data["low"].iloc[j]), float(data["high"].iloc[j])
        invalidation = lower if event.direction == "BULLISH" else upper
        result.append(OrderBlock(
            event.direction, lower, upper, j, i, event.level, invalidation
        ))
    return result


def ote_zone(
    swing_low: float,
    swing_high: float,
    direction: Direction,
    impulse_start_index: int,
    impulse_end_index: int,
    shallow_ratio: float = 0.62,
    deep_ratio: float = 0.79,
) -> OTEZone:
    """Calculate 62–79% retracement zone of an explicitly supplied impulse leg.

    Caller must supply swings already confirmed at the decision time. This
    helper does not discover anchors and does not produce a trade signal.
    """
    if swing_low <= 0 or swing_high <= swing_low:
        raise ValueError("swing_high must be greater than positive swing_low")
    if not 0 < shallow_ratio < deep_ratio < 1:
        raise ValueError("retracement ratios must satisfy 0 < shallow < deep < 1")
    if impulse_start_index < 0 or impulse_end_index <= impulse_start_index:
        raise ValueError("impulse indices must be ordered and non-negative")
    width = swing_high - swing_low
    if direction == "BULLISH":
        lower = swing_high - width * deep_ratio
        upper = swing_high - width * shallow_ratio
    else:
        lower = swing_low + width * shallow_ratio
        upper = swing_low + width * deep_ratio
    return OTEZone(
        direction, swing_low, swing_high, lower, upper,
        shallow_ratio, deep_ratio, impulse_start_index, impulse_end_index,
    )
