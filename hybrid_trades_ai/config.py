"""Conservative defaults for the first research-only scalping engine."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ScalpingConfig:
    fast_ema: int = 9
    slow_ema: int = 21
    rsi_period: int = 14
    atr_period: int = 14
    breakout_lookback: int = 5
    minimum_bars: int = 60
    minimum_score: float = 0.75
    maximum_spread_to_target: float = 0.20
    target_atr_multiple: float = 1.20
    stop_atr_multiple: float = 1.00
    maximum_signal_age_seconds: int = 30
    require_m5_context: bool = True
    require_m15_context: bool = True
