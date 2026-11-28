"""Read-only MetaTrader 5 data adapter.

This module deliberately exposes no order placement, modification or closing methods.
The terminal must already be logged in by the user; credentials are never requested
or stored by this package.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
from typing import Any, Mapping


class MT5ReadOnlyError(RuntimeError):
    """Base exception for read-only MT5 integration errors."""


class MT5ConnectionError(MT5ReadOnlyError):
    """Raised when the MT5 terminal cannot be initialized or queried."""


class MT5SafetyError(MT5ReadOnlyError):
    """Raised when the connected account is not confirmed as a demo account."""


class MT5DataError(MT5ReadOnlyError):
    """Raised when MT5 returns missing or invalid market data."""


@dataclass(frozen=True)
class AccountSnapshot:
    server: str
    currency: str
    trade_mode: str
    is_demo: bool
    balance: float
    equity: float
    margin: float
    margin_free: float
    observed_at: datetime

    def as_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["observed_at"] = self.observed_at.isoformat()
        return result


@dataclass(frozen=True)
class SymbolSpecification:
    name: str
    description: str
    currency_base: str
    currency_profit: str
    currency_margin: str
    digits: int
    point: float
    trade_tick_size: float
    trade_tick_value: float
    trade_contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    trade_stops_level: int
    trade_freeze_level: int
    trade_mode: int
    visible: bool

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finite_number(value: Any, field_name: str, *, allow_zero: bool = True) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise MT5DataError(f"Invalid numeric field from MT5: {field_name}") from exc
    if not math.isfinite(number) or (not allow_zero and number <= 0):
        raise MT5DataError(f"Invalid numeric field from MT5: {field_name}")
    if allow_zero and number < 0:
        raise MT5DataError(f"Negative numeric field from MT5: {field_name}")
    return number


class MT5ReadOnlyClient:
    """Small, injectable adapter for read-only MT5 account and market data."""

    def __init__(
        self,
        api: Any | None = None,
        *,
        terminal_path: str | None = None,
        require_demo: bool = True,
    ) -> None:
        self._api = api
        self._terminal_path = terminal_path
        self._require_demo = require_demo
        self._initialized_here = False
        self._connected = False

    def _load_api(self) -> Any:
        if self._api is None:
            try:
                import MetaTrader5 as mt5
            except ImportError as exc:
                raise MT5ConnectionError(
                    'MetaTrader5 is not installed. Install with: '
                    'python -m pip install -e ".[mt5]"'
                ) from exc
            self._api = mt5
        return self._api

    def connect(self) -> AccountSnapshot:
        """Initialize the terminal and verify the logged-in account; never logs in."""
        api = self._load_api()
        if not self._connected:
            kwargs = {"path": self._terminal_path} if self._terminal_path else {}
            initialized = api.initialize(**kwargs)
            if not initialized:
                detail = api.last_error() if hasattr(api, "last_error") else "unknown error"
                raise MT5ConnectionError(f"MT5 initialize() failed: {detail}")
            self._initialized_here = True
            self._connected = True
        try:
            return self.account_snapshot()
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Shut down only a terminal session initialized by this client."""
        if self._initialized_here and self._api is not None:
            self._api.shutdown()
        self._initialized_here = False
        self._connected = False

    def __enter__(self) -> "MT5ReadOnlyClient":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def _require_connection(self) -> Any:
        if not self._connected:
            raise MT5ConnectionError("Call connect() before requesting MT5 data.")
        return self._load_api()

    def account_snapshot(self) -> AccountSnapshot:
        api = self._require_connection()
        info = api.account_info()
        if info is None:
            detail = api.last_error() if hasattr(api, "last_error") else "no account info"
            raise MT5ConnectionError(f"MT5 account_info() failed: {detail}")

        mode = int(getattr(info, "trade_mode", -1))
        demo_mode = int(getattr(api, "ACCOUNT_TRADE_MODE_DEMO", 0))
        is_demo = mode == demo_mode
        if self._require_demo and not is_demo:
            raise MT5SafetyError(
                "Connected account is not confirmed as a demo account; "
                "read-only integration is locked by the demo-only policy."
            )

        return AccountSnapshot(
            server=str(getattr(info, "server", "") or ""),
            currency=str(getattr(info, "currency", "") or ""),
            trade_mode=str(mode),
            is_demo=is_demo,
            balance=_finite_number(getattr(info, "balance", None), "balance"),
            equity=_finite_number(getattr(info, "equity", None), "equity"),
            margin=_finite_number(getattr(info, "margin", None), "margin"),
            margin_free=_finite_number(getattr(info, "margin_free", None), "margin_free"),
            observed_at=datetime.now(timezone.utc),
        )

    def list_symbols(self, *, visible_only: bool = False) -> list[str]:
        api = self._require_connection()
        symbols = api.symbols_get()
        if symbols is None:
            detail = api.last_error() if hasattr(api, "last_error") else "no symbols"
            raise MT5DataError(f"MT5 symbols_get() failed: {detail}")
        names = []
        for item in symbols:
            name = str(getattr(item, "name", "") or "")
            visible = bool(getattr(item, "visible", False))
            if name and (visible or not visible_only):
                names.append(name)
        return sorted(set(names))

    def symbol_specification(self, symbol: str) -> SymbolSpecification:
        api = self._require_connection()
        if not symbol or not symbol.strip():
            raise ValueError("symbol must be a non-empty MT5 symbol name")
        info = api.symbol_info(symbol)
        if info is None:
            detail = api.last_error() if hasattr(api, "last_error") else "unknown symbol"
            raise MT5DataError(f"MT5 symbol_info({symbol!r}) failed: {detail}")

        return SymbolSpecification(
            name=str(getattr(info, "name", symbol)),
            description=str(getattr(info, "description", "") or ""),
            currency_base=str(getattr(info, "currency_base", "") or ""),
            currency_profit=str(getattr(info, "currency_profit", "") or ""),
            currency_margin=str(getattr(info, "currency_margin", "") or ""),
            digits=int(getattr(info, "digits", 0)),
            point=_finite_number(getattr(info, "point", None), "point", allow_zero=False),
            trade_tick_size=_finite_number(
                getattr(info, "trade_tick_size", None), "trade_tick_size", allow_zero=False
            ),
            trade_tick_value=_finite_number(
                getattr(info, "trade_tick_value", None), "trade_tick_value"
            ),
            trade_contract_size=_finite_number(
                getattr(info, "trade_contract_size", None), "trade_contract_size", allow_zero=False
            ),
            volume_min=_finite_number(getattr(info, "volume_min", None), "volume_min", allow_zero=False),
            volume_max=_finite_number(getattr(info, "volume_max", None), "volume_max", allow_zero=False),
            volume_step=_finite_number(getattr(info, "volume_step", None), "volume_step", allow_zero=False),
            trade_stops_level=int(getattr(info, "trade_stops_level", 0)),
            trade_freeze_level=int(getattr(info, "trade_freeze_level", 0)),
            trade_mode=int(getattr(info, "trade_mode", 0)),
            visible=bool(getattr(info, "visible", False)),
        )

    def latest_tick(self, symbol: str) -> dict[str, Any]:
        api = self._require_connection()
        tick = api.symbol_info_tick(symbol)
        if tick is None:
            detail = api.last_error() if hasattr(api, "last_error") else "no tick"
            raise MT5DataError(f"MT5 symbol_info_tick({symbol!r}) failed: {detail}")
        time_msc = int(getattr(tick, "time_msc", 0) or 0)
        time_seconds = time_msc / 1000 if time_msc else float(getattr(tick, "time", 0))
        if time_seconds <= 0:
            raise MT5DataError(f"MT5 returned an invalid tick timestamp for {symbol!r}")
        bid = _finite_number(getattr(tick, "bid", None), "tick.bid", allow_zero=False)
        ask = _finite_number(getattr(tick, "ask", None), "tick.ask", allow_zero=False)
        if ask < bid:
            raise MT5DataError(f"MT5 returned crossed bid/ask prices for {symbol!r}")
        return {
            "symbol": symbol,
            "bid": bid,
            "ask": ask,
            "last": _finite_number(getattr(tick, "last", 0.0), "tick.last"),
            "volume": _finite_number(getattr(tick, "volume", 0.0), "tick.volume"),
            "time": datetime.fromtimestamp(time_seconds, tz=timezone.utc).isoformat(),
            "spread_price": ask - bid,
        }

    def rates(
        self,
        symbol: str,
        timeframe: str,
        *,
        count: int = 200,
        start_pos: int = 0,
    ) -> list[dict[str, Any]]:
        """Return OHLCV bars as dictionaries with UTC timestamps."""
        api = self._require_connection()
        if count < 1 or start_pos < 0:
            raise ValueError("count must be positive and start_pos cannot be negative")
        key = timeframe.upper()
        constant_name = f"TIMEFRAME_{key}"
        if not hasattr(api, constant_name):
            raise ValueError(f"Unsupported MT5 timeframe: {timeframe}")
        raw = api.copy_rates_from_pos(symbol, getattr(api, constant_name), start_pos, count)
        if raw is None or len(raw) == 0:
            detail = api.last_error() if hasattr(api, "last_error") else "no rates"
            raise MT5DataError(f"MT5 returned no rates for {symbol!r} {key}: {detail}")

        bars: list[dict[str, Any]] = []
        for row in raw:
            timestamp = int(row["time"])
            if timestamp <= 0:
                raise MT5DataError("MT5 returned an invalid candle timestamp")
            bar = {
                "time": datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(),
                "open": _finite_number(row["open"], "bar.open", allow_zero=False),
                "high": _finite_number(row["high"], "bar.high", allow_zero=False),
                "low": _finite_number(row["low"], "bar.low", allow_zero=False),
                "close": _finite_number(row["close"], "bar.close", allow_zero=False),
                "tick_volume": _finite_number(row["tick_volume"], "bar.tick_volume"),
                "spread": int(row["spread"]),
                "real_volume": _finite_number(row["real_volume"], "bar.real_volume"),
            }
            if bar["high"] < max(bar["open"], bar["close"], bar["low"]):
                raise MT5DataError("MT5 candle high is inconsistent with OHLC values")
            if bar["low"] > min(bar["open"], bar["close"], bar["high"]):
                raise MT5DataError("MT5 candle low is inconsistent with OHLC values")
            bars.append(bar)
        return bars
