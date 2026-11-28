"""First deterministic scalping baseline. It never places trades."""

from datetime import datetime, timezone

import pandas as pd

from .config import ScalpingConfig
from .indicators import atr, ema, rsi, validate_candles
from .models import Action, Decision, MarketSnapshot


class ScalpingEngine:
    """M1 trigger with M5/M15 trend context and transaction-cost filter.

    This is an experimental baseline, not a claim of profitability. Decisions
    are research-only and must not be connected directly to order execution.
    """

    def __init__(self, config: ScalpingConfig | None = None) -> None:
        self.config = config or ScalpingConfig()

    def _wait(self, symbol: str, *reasons: str) -> Decision:
        return Decision(
            symbol=symbol,
            action=Action.WAIT,
            strategy="baseline_m1_trend_pullback",
            score=0.0,
            reasons=tuple(reasons),
        )

    @staticmethod
    def _context_direction(snapshot: MarketSnapshot, fast: int, slow: int) -> int:
        validate_candles(snapshot.candles, slow + 2)
        close = snapshot.candles["close"].astype(float)
        fast_value = float(ema(close, fast).iloc[-1])
        slow_value = float(ema(close, slow).iloc[-1])
        if fast_value > slow_value and float(close.iloc[-1]) > fast_value:
            return 1
        if fast_value < slow_value and float(close.iloc[-1]) < fast_value:
            return -1
        return 0

    def analyse(
        self,
        m1: MarketSnapshot,
        m5: MarketSnapshot | None = None,
        m15: MarketSnapshot | None = None,
        now: datetime | None = None,
    ) -> Decision:
        cfg = self.config
        symbol = m1.symbol

        if not symbol or not isinstance(m1.spread_price, (int, float)):
            return self._wait(symbol or "UNKNOWN", "invalid_symbol_or_spread")
        if m1.spread_price < 0:
            return self._wait(symbol, "negative_spread_rejected")
        try:
            validate_candles(m1.candles, max(cfg.minimum_bars, cfg.slow_ema + 2))
        except (TypeError, ValueError) as exc:
            return self._wait(symbol, f"invalid_m1_data:{exc}")

        current_time = now or datetime.now(timezone.utc)
        if m1.timestamp is not None:
            stamp = m1.timestamp
            if stamp.tzinfo is None:
                return self._wait(symbol, "naive_timestamp_rejected")
            age = (current_time - stamp).total_seconds()
            if age < -2 or age > cfg.maximum_signal_age_seconds:
                return self._wait(symbol, "stale_or_future_market_data")

        if cfg.require_m5_context and m5 is None:
            return self._wait(symbol, "m5_context_missing")
        if cfg.require_m15_context and m15 is None:
            return self._wait(symbol, "m15_context_missing")

        try:
            directions = []
            for context in (m5, m15):
                if context is not None:
                    if context.symbol != symbol:
                        return self._wait(symbol, "context_symbol_mismatch")
                    directions.append(
                        self._context_direction(context, cfg.fast_ema, cfg.slow_ema)
                    )
        except (TypeError, ValueError) as exc:
            return self._wait(symbol, f"invalid_context_data:{exc}")

        if directions and any(direction == 0 for direction in directions):
            return self._wait(symbol, "context_trend_not_clear")
        if directions and len(set(directions)) != 1:
            return self._wait(symbol, "timeframe_context_conflict")

        candles = m1.candles
        close = candles["close"].astype(float)
        fast_line = ema(close, cfg.fast_ema)
        slow_line = ema(close, cfg.slow_ema)
        rsi_line = rsi(close, cfg.rsi_period)
        atr_line = atr(candles, cfg.atr_period)

        last_close = float(close.iloc[-1])
        fast_now = float(fast_line.iloc[-1])
        slow_now = float(slow_line.iloc[-1])
        rsi_now = float(rsi_line.iloc[-1])
        atr_now = float(atr_line.iloc[-1])

        if not all(pd.notna(v) for v in (rsi_now, atr_now)):
            return self._wait(symbol, "indicators_not_ready")
        if atr_now <= 0:
            return self._wait(symbol, "zero_or_invalid_atr")

        direction = 1 if fast_now > slow_now and last_close > fast_now else (
            -1 if fast_now < slow_now and last_close < fast_now else 0
        )
        if direction == 0:
            return self._wait(symbol, "m1_trend_not_aligned")
        if directions and direction != directions[0]:
            return self._wait(symbol, "m1_context_direction_conflict")

        if direction == 1 and not (50.0 < rsi_now < 72.0):
            return self._wait(symbol, "rsi_not_supportive_or_overextended")
        if direction == -1 and not (28.0 < rsi_now < 50.0):
            return self._wait(symbol, "rsi_not_supportive_or_overextended")

        # Require a fresh close beyond the previous completed candles' range.
        lookback = cfg.breakout_lookback
        prior = candles.iloc[-(lookback + 1):-1]
        if direction == 1:
            breakout = last_close > float(prior["high"].max())
        else:
            breakout = last_close < float(prior["low"].min())
        if not breakout:
            return self._wait(symbol, "no_confirmed_micro_breakout")

        target_distance = atr_now * cfg.target_atr_multiple
        if m1.spread_price > target_distance * cfg.maximum_spread_to_target:
            return self._wait(symbol, "transaction_cost_too_high")

        score = 0.80
        if direction == 1 and 55.0 <= rsi_now <= 65.0:
            score += 0.05
        elif direction == -1 and 35.0 <= rsi_now <= 45.0:
            score += 0.05

        entry = last_close
        stop_distance = atr_now * cfg.stop_atr_multiple
        if direction == 1:
            action = Action.BUY
            stop = entry - stop_distance
            target = entry + target_distance
        else:
            action = Action.SELL
            stop = entry + stop_distance
            target = entry - target_distance

        return Decision(
            symbol=symbol,
            action=action,
            strategy="baseline_m1_trend_breakout",
            score=min(score, 1.0),
            reasons=(
                "m1_ema_direction_aligned",
                "m5_m15_context_aligned",
                "rsi_confirmation",
                "micro_range_breakout_confirmed",
                "spread_within_target_cost_budget",
                "research_only_no_execution",
            ),
            entry_reference=entry,
            stop_reference=stop,
            target_reference=target,
            expires_after_seconds=cfg.maximum_signal_age_seconds,
            research_only=True,
        )
