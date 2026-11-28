"""Price Action Engine V2 research primitives.

Adds confirmed-pivot support/resistance clustering, ATR-normalized candle
displacement, and a finite breakout/retest detector. This module never places
orders and does not infer institutional intent.
"""
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .indicators import atr, validate_candles
from .price_action import confirmed_swings


@dataclass(frozen=True)
class PriceZone:
    """A price band built only from pivots confirmed by the dataset end."""

    lower: float
    upper: float
    midpoint: float
    touches: int
    first_confirmation_index: int
    last_confirmation_index: int


@dataclass(frozen=True)
class Displacement:
    direction: Literal["BULLISH", "BEARISH"]
    bar_index: int
    body_size: float
    atr_value: float
    body_atr_ratio: float


@dataclass(frozen=True)
class BreakoutRetest:
    direction: Literal["BULLISH", "BEARISH"]
    zone: PriceZone
    breakout_index: int
    retest_index: int
    confirmation_index: int


def support_resistance_zones(
    candles: pd.DataFrame,
    tolerance: float,
    left_bars: int = 2,
    right_bars: int = 2,
    minimum_touches: int = 2,
) -> list[PriceZone]:
    """Cluster confirmed swing prices into bands using a fixed price tolerance.

    Each pivot contributes once. A zone is descriptive context, not an entry
    signal. The tolerance must be supplied in the instrument's price units.
    """
    if tolerance <= 0:
        raise ValueError("tolerance must be positive")
    if minimum_touches < 2:
        raise ValueError("minimum_touches must be at least 2")
    swings = confirmed_swings(candles, left_bars, right_bars)
    ordered = sorted(swings, key=lambda point: point.price)
    clusters: list[list] = []
    for swing in ordered:
        if not clusters:
            clusters.append([swing])
            continue
        current = clusters[-1]
        centre = sum(point.price for point in current) / len(current)
        if abs(swing.price - centre) <= tolerance:
            current.append(swing)
        else:
            clusters.append([swing])

    zones = []
    for cluster in clusters:
        if len(cluster) < minimum_touches:
            continue
        prices = [point.price for point in cluster]
        confirmations = [point.confirmation_index for point in cluster]
        lower, upper = min(prices), max(prices)
        zones.append(
            PriceZone(
                lower=lower,
                upper=upper,
                midpoint=(lower + upper) / 2.0,
                touches=len(cluster),
                first_confirmation_index=min(confirmations),
                last_confirmation_index=max(confirmations),
            )
        )
    return sorted(zones, key=lambda zone: zone.midpoint)


def atr_displacements(
    candles: pd.DataFrame,
    atr_period: int = 14,
    minimum_body_atr: float = 1.0,
    minimum_close_location: float = 0.7,
) -> list[Displacement]:
    """Find large directional candle bodies relative to trailing ATR."""
    if atr_period < 1:
        raise ValueError("atr_period must be positive")
    if minimum_body_atr <= 0:
        raise ValueError("minimum_body_atr must be positive")
    if not 0.5 <= minimum_close_location <= 1.0:
        raise ValueError("minimum_close_location must be between 0.5 and 1")
    validate_candles(candles, atr_period + 1)
    atr_values = atr(candles, atr_period)
    events = []
    for index in range(len(candles)):
        value = float(atr_values.iloc[index]) if pd.notna(atr_values.iloc[index]) else 0.0
        if value <= 0:
            continue
        row = candles.iloc[index]
        opening, high, low, close = (
            float(row[key]) for key in ("open", "high", "low", "close")
        )
        candle_range = high - low
        if candle_range <= 0:
            continue
        body = abs(close - opening)
        ratio = body / value
        if ratio < minimum_body_atr:
            continue
        if close > opening and (close - low) / candle_range >= minimum_close_location:
            events.append(Displacement("BULLISH", index, body, value, ratio))
        elif close < opening and (high - close) / candle_range >= minimum_close_location:
            events.append(Displacement("BEARISH", index, body, value, ratio))
    return events


def breakout_retests(
    candles: pd.DataFrame,
    zones: list[PriceZone],
    maximum_wait_bars: int = 5,
) -> list[BreakoutRetest]:
    """Detect close breakout followed by a later retest and hold of the zone.

    A bullish breakout closes above zone.upper; a bearish breakout closes
    below zone.lower. A later candle must overlap the zone and close back
    beyond the broken boundary. Unretested breakouts expire after the configured
    number of subsequent bars. This is a pattern detector, not a trade signal.
    """
    if maximum_wait_bars < 1:
        raise ValueError("maximum_wait_bars must be positive")
    validate_candles(candles, 2)
    events = []
    for zone in zones:
        if zone.lower > zone.upper:
            raise ValueError("zone lower cannot exceed zone upper")
        pending: tuple[str, int] | None = None
        for index in range(len(candles)):
            opening = float(candles["open"].iloc[index])
            high = float(candles["high"].iloc[index])
            low = float(candles["low"].iloc[index])
            close = float(candles["close"].iloc[index])
            if pending is not None:
                direction, breakout_index = pending
                age = index - breakout_index
                if age > maximum_wait_bars:
                    pending = None
                elif age >= 1 and low <= zone.upper and high >= zone.lower:
                    held = close > zone.upper if direction == "BULLISH" else close < zone.lower
                    if held:
                        events.append(
                            BreakoutRetest(direction, zone, breakout_index, index, index)
                        )
                    pending = None
                    continue
            if pending is None:
                if close > zone.upper and opening <= zone.upper:
                    pending = ("BULLISH", index)
                elif close < zone.lower and opening >= zone.lower:
                    pending = ("BEARISH", index)
    return events
