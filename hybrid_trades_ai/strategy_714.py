"""Configurable, research-only interpretation of the 714 time-window method.

This module does not place orders. It uses timezone-aware M5 candles, observes
one hour, waits 15 minutes, then checks for a micro-structure break in the
opposite direction. Session times are SAST (Africa/Johannesburg).
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from .indicators import validate_candles
from .models import Action, Decision

SAST = ZoneInfo("Africa/Johannesburg")

FOREX_SESSIONS = (time(7, 0), time(13, 0), time(16, 0))
SYNTHETIC_REFERENCE_SESSIONS = (
    time(9, 0), time(11, 0), time(15, 0), time(18, 0), time(20, 0)
)


@dataclass(frozen=True)
class SevenFourteenConfig:
    observation_minutes: int = 60
    entry_delay_minutes: int = 15
    structure_lookback: int = 3
    minimum_observation_move_atr: float = 0.15
    variant: str = "fade"
    forex_sessions: tuple[time, ...] = FOREX_SESSIONS
    synthetic_sessions: tuple[time, ...] = SYNTHETIC_REFERENCE_SESSIONS


class SevenFourteenEngine:
    """Evaluate one configured 714 observation window on M5 candle data."""

    def __init__(self, config: SevenFourteenConfig | None = None) -> None:
        self.config = config or SevenFourteenConfig()
        if self.config.variant not in {"fade", "continuation"}:
            raise ValueError("variant must be 'fade' or 'continuation'")

    @staticmethod
    def _wait(symbol: str, *reasons: str) -> Decision:
        return Decision(
            symbol=symbol,
            action=Action.WAIT,
            strategy="714_time_window",
            score=0.0,
            reasons=tuple(reasons),
            research_only=True,
        )

    @staticmethod
    def _normalize_index(frame: pd.DataFrame) -> pd.DataFrame:
        data = frame.copy()
        if not isinstance(data.index, pd.DatetimeIndex):
            if "time" not in data.columns:
                raise ValueError("M5 candles need a DatetimeIndex or a time column")
            data["time"] = pd.to_datetime(data["time"], utc=True, errors="coerce")
            data = data.set_index("time")
        if data.index.tz is None:
            raise ValueError("naive candle timestamps rejected; timezone is required")
        return data.sort_index()

    def analyse(
        self,
        symbol: str,
        m5_candles: pd.DataFrame,
        session_start: time,
        now: datetime,
        spread_price: float,
        atr_price: float,
    ) -> Decision:
        if not symbol:
            return self._wait("UNKNOWN", "invalid_symbol")
        if now.tzinfo is None:
            return self._wait(symbol, "naive_current_time_rejected")
        if spread_price < 0 or atr_price <= 0:
            return self._wait(symbol, "invalid_spread_or_atr")
        if self.config.observation_minutes <= 0 or self.config.entry_delay_minutes < 0:
            return self._wait(symbol, "invalid_time_configuration")

        try:
            data = self._normalize_index(m5_candles)
            validate_candles(data, self.config.structure_lookback + 4)
        except (TypeError, ValueError) as exc:
            return self._wait(symbol, f"invalid_m5_data:{exc}")

        now_sast = now.astimezone(SAST)
        start = datetime.combine(now_sast.date(), session_start, tzinfo=SAST)
        end = start + timedelta(minutes=self.config.observation_minutes)
        eligible_at = end + timedelta(minutes=self.config.entry_delay_minutes)

        if now_sast < eligible_at:
            return self._wait(symbol, "714_observation_or_15_minute_wait_in_progress")

        # Convert candle index into SAST for exact session boundaries.
        local_index = data.index.tz_convert(SAST)
        data = data.copy()
        data.index = local_index

        observed = data[(data.index >= start) & (data.index < end)]
        expected_bars = self.config.observation_minutes // 5
        if len(observed) < expected_bars:
            return self._wait(symbol, "incomplete_714_observation_window")

        # Use only completed M5 bars after the waiting period.
        post = data[data.index >= eligible_at]
        if len(post) < self.config.structure_lookback + 1:
            return self._wait(symbol, "insufficient_post_window_confirmation_bars")

        observation_open = float(observed.iloc[0]["open"])
        observation_close = float(observed.iloc[-1]["close"])
        movement = observation_close - observation_open
        if abs(movement) < atr_price * self.config.minimum_observation_move_atr:
            return self._wait(symbol, "observation_window_direction_too_weak")

        observed_direction = 1 if movement > 0 else -1
        trade_direction = (
            -observed_direction if self.config.variant == "fade"
            else observed_direction
        )

        confirmation = post.iloc[-(self.config.structure_lookback + 1):]
        last_close = float(confirmation.iloc[-1]["close"])
        prior = confirmation.iloc[:-1]
        if trade_direction == 1:
            structure_confirmed = last_close > float(prior["high"].max())
        else:
            structure_confirmed = last_close < float(prior["low"].min())

        if not structure_confirmed:
            return self._wait(symbol, "714_post_window_structure_not_confirmed")

        # Cost filter is intentionally relative to current ATR, not a fixed pip count.
        estimated_target_distance = atr_price
        if spread_price > estimated_target_distance * 0.20:
            return self._wait(symbol, "714_spread_cost_filter_failed")

        action = Action.BUY if trade_direction == 1 else Action.SELL
        return Decision(
            symbol=symbol,
            action=action,
            strategy=f"714_{self.config.variant}",
            score=0.75,
            reasons=(
                "sast_observation_window_completed",
                "15_minute_post_window_wait_completed",
                "observation_direction_measured",
                "post_window_micro_structure_confirmed",
                "spread_cost_filter_passed",
                "research_only_no_execution",
            ),
            entry_reference=last_close,
            expires_after_seconds=60,
            research_only=True,
        )
