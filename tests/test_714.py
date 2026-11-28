from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from hybrid_trades_ai.models import Action
from hybrid_trades_ai.strategy_714 import SevenFourteenEngine, SevenFourteenConfig

SAST = ZoneInfo("Africa/Johannesburg")


def make_bars():
    # Rising observation window, followed by a sharp bearish structure break.
    idx = pd.date_range("2026-01-05 07:00", periods=20, freq="5min", tz=SAST)
    close = np.array(
        [100.0, 100.1, 100.2, 100.3, 100.4, 100.5, 100.6, 100.7, 100.8, 100.9,
         101.0, 100.95, 100.90, 100.85, 100.80, 100.75, 100.70, 100.65, 100.60, 100.0]
    )
    return pd.DataFrame({
        "open": close - 0.02,
        "high": close + 0.03,
        "low": close - 0.03,
        "close": close,
    }, index=idx)


def test_714_waits_until_one_hour_plus_15_minutes():
    engine = SevenFourteenEngine()
    result = engine.analyse(
        "EURUSD", make_bars(), time(7, 0),
        datetime(2026, 1, 5, 8, 10, tzinfo=SAST), 0.0001, 0.2
    )
    assert result.action is Action.WAIT
    assert "714_observation_or_15_minute_wait_in_progress" in result.reasons


def test_714_rejects_naive_now_timestamp():
    result = SevenFourteenEngine().analyse(
        "EURUSD", make_bars(), time(7, 0),
        datetime(2026, 1, 5, 8, 20), 0.0001, 0.2
    )
    assert result.action is Action.WAIT
    assert "naive_current_time_rejected" in result.reasons


def test_714_output_is_research_only():
    result = SevenFourteenEngine().analyse(
        "EURUSD", make_bars(), time(7, 0),
        datetime(2026, 1, 5, 8, 40, tzinfo=SAST), 0.0001, 0.2
    )
    assert result.research_only is True
    assert result.action in (Action.BUY, Action.SELL, Action.WAIT)


def test_invalid_variant_rejected():
    try:
        SevenFourteenEngine(SevenFourteenConfig(variant="guess"))
    except ValueError:
        return
    raise AssertionError("unsupported 714 variant should be rejected")
