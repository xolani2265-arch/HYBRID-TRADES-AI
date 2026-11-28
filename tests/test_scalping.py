from datetime import datetime, timezone

import numpy as np
import pandas as pd

from hybrid_trades_ai.models import Action, MarketSnapshot
from hybrid_trades_ai.scalping import ScalpingEngine


def candles_from_close(close):
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({
        "open": close - 0.02,
        "high": close + 0.10,
        "low": close - 0.10,
        "close": close,
        "tick_volume": np.full(len(close), 100),
    })


def snapshot(symbol, timeframe, frame, spread=0.01):
    return MarketSnapshot(
        symbol=symbol,
        timeframe=timeframe,
        candles=frame,
        spread_price=spread,
        timestamp=datetime.now(timezone.utc),
    )


def test_missing_context_returns_wait():
    values = np.linspace(100, 101, 80)
    m1 = snapshot("Volatility 75 Index", "M1", candles_from_close(values))
    result = ScalpingEngine().analyse(m1)
    assert result.action is Action.WAIT
    assert "m5_context_missing" in result.reasons


def test_symbol_mismatch_returns_wait():
    values = np.linspace(100, 101, 80)
    frame = candles_from_close(values)
    engine = ScalpingEngine()
    result = engine.analyse(
        snapshot("Volatility 75 Index", "M1", frame),
        snapshot("Other Symbol", "M5", frame),
        snapshot("Volatility 75 Index", "M15", frame),
    )
    assert result.action is Action.WAIT
    assert "context_symbol_mismatch" in result.reasons


def test_negative_spread_returns_wait():
    values = np.linspace(100, 101, 80)
    frame = candles_from_close(values)
    result = ScalpingEngine().analyse(
        snapshot("Volatility 75 Index", "M1", frame, spread=-0.1),
        snapshot("Volatility 75 Index", "M5", frame),
        snapshot("Volatility 75 Index", "M15", frame),
    )
    assert result.action is Action.WAIT
    assert "negative_spread_rejected" in result.reasons


def test_output_is_always_research_only():
    values = np.linspace(100, 101, 80)
    frame = candles_from_close(values)
    result = ScalpingEngine().analyse(
        snapshot("Volatility 75 Index", "M1", frame),
        snapshot("Volatility 75 Index", "M5", frame),
        snapshot("Volatility 75 Index", "M15", frame),
    )
    assert result.research_only is True
    assert result.action in (Action.BUY, Action.SELL, Action.WAIT)
