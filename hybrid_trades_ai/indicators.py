"""Small, transparent indicator functions for the baseline strategy."""

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = {"open", "high", "low", "close"}


def validate_candles(candles: pd.DataFrame, minimum_bars: int = 2) -> None:
    if not isinstance(candles, pd.DataFrame):
        raise TypeError("candles must be a pandas DataFrame")
    missing = REQUIRED_COLUMNS.difference(candles.columns)
    if missing:
        raise ValueError(f"missing candle columns: {sorted(missing)}")
    if len(candles) < minimum_bars:
        raise ValueError(f"need at least {minimum_bars} candles; received {len(candles)}")
    values = candles[["open", "high", "low", "close"]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("candles contain missing or non-finite OHLC values")
    if (candles["high"] < candles["low"]).any():
        raise ValueError("candle high cannot be below candle low")
    if (candles[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive")


def ema(series: pd.Series, period: int) -> pd.Series:
    if period < 1:
        raise ValueError("period must be positive")
    return series.astype(float).ewm(span=period, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    if period < 2:
        raise ValueError("RSI period must be at least 2")
    delta = close.astype(float).diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = losses.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    relative_strength = avg_gain / avg_loss.replace(0, np.nan)
    result = 100 - (100 / (1 + relative_strength))
    result = result.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    result = result.mask((avg_gain == 0) & (avg_loss > 0), 0.0)
    return result


def atr(candles: pd.DataFrame, period: int = 14) -> pd.Series:
    if period < 1:
        raise ValueError("ATR period must be positive")
    previous_close = candles["close"].shift(1)
    true_range = pd.concat(
        [
            candles["high"] - candles["low"],
            (candles["high"] - previous_close).abs(),
            (candles["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
