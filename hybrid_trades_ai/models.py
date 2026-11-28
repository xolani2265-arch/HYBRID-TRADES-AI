"""Typed data structures shared by the scalping research engine."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Action(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    WAIT = "WAIT"


@dataclass(frozen=True)
class MarketSnapshot:
    """Validated OHLCV candles and current spread for one timeframe."""

    symbol: str
    timeframe: str
    candles: Any
    spread_price: float
    timestamp: datetime | None = None


@dataclass(frozen=True)
class Decision:
    symbol: str
    action: Action
    strategy: str
    score: float
    reasons: tuple[str, ...] = field(default_factory=tuple)
    entry_reference: float | None = None
    stop_reference: float | None = None
    target_reference: float | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_after_seconds: int = 30
    research_only: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "action": self.action.value,
            "strategy": self.strategy,
            "score": round(self.score, 4),
            "reasons": list(self.reasons),
            "entry_reference": self.entry_reference,
            "stop_reference": self.stop_reference,
            "target_reference": self.target_reference,
            "created_at": self.created_at.isoformat(),
            "expires_after_seconds": self.expires_after_seconds,
            "research_only": self.research_only,
        }
