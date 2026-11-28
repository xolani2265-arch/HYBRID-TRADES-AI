from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from hybrid_trades_ai.mt5_connector import (
    MT5ConnectionError,
    MT5DataError,
    MT5ReadOnlyClient,
    MT5SafetyError,
)


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    TIMEFRAME_M1 = 1
    TIMEFRAME_M5 = 5

    def __init__(self, *, trade_mode=0, initialize_ok=True):
        self.trade_mode = trade_mode
        self.initialize_ok = initialize_ok
        self.shutdown_calls = 0
        self.initialize_calls = 0

    def initialize(self, **kwargs):
        self.initialize_calls += 1
        return self.initialize_ok

    def shutdown(self):
        self.shutdown_calls += 1

    def last_error(self):
        return (1, "fake error")

    def account_info(self):
        return SimpleNamespace(
            trade_mode=self.trade_mode, server="Deriv-Demo", currency="USD",
            balance=1000.0, equity=1010.0, margin=10.0, margin_free=1000.0,
        )

    def symbols_get(self):
        return [
            SimpleNamespace(name="Volatility 75 Index", visible=True),
            SimpleNamespace(name="EURUSD", visible=False),
        ]

    def symbol_info(self, symbol):
        return SimpleNamespace(
            name=symbol, description="test symbol", currency_base="",
            currency_profit="USD", currency_margin="USD", digits=2, point=0.01,
            trade_tick_size=0.01, trade_tick_value=1.0, trade_contract_size=1.0,
            volume_min=0.001, volume_max=100.0, volume_step=0.001,
            trade_stops_level=0, trade_freeze_level=0, trade_mode=4, visible=True,
        )

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(
            time=1_800_000_000, time_msc=1_800_000_000_000,
            bid=100.0, ask=100.2, last=100.1, volume=3.0,
        )

    def copy_rates_from_pos(self, symbol, timeframe, start_pos, count):
        return [{
            "time": 1_800_000_000, "open": 100.0, "high": 102.0,
            "low": 99.0, "close": 101.0, "tick_volume": 25,
            "spread": 20, "real_volume": 0,
        }]


def test_connect_requires_demo_and_returns_sanitized_account_snapshot():
    client = MT5ReadOnlyClient(api=FakeMT5())
    account = client.connect()
    assert account.is_demo is True
    assert account.server == "Deriv-Demo"
    assert account.balance == 1000.0
    assert "login" not in account.as_dict()
    client.close()


def test_live_account_is_rejected_by_default_and_session_is_shutdown():
    api = FakeMT5(trade_mode=1)
    client = MT5ReadOnlyClient(api=api)
    with pytest.raises(MT5SafetyError):
        client.connect()
    assert api.shutdown_calls == 1


def test_initialize_failure_raises_connection_error():
    api = FakeMT5(initialize_ok=False)
    client = MT5ReadOnlyClient(api=api)
    with pytest.raises(MT5ConnectionError, match="initialize"):
        client.connect()


def test_data_methods_require_connection():
    client = MT5ReadOnlyClient(api=FakeMT5())
    with pytest.raises(MT5ConnectionError):
        client.list_symbols()


def test_symbol_discovery_and_visibility_filter():
    client = MT5ReadOnlyClient(api=FakeMT5())
    client.connect()
    assert client.list_symbols() == ["EURUSD", "Volatility 75 Index"]
    assert client.list_symbols(visible_only=True) == ["Volatility 75 Index"]
    client.close()


def test_symbol_specification_reads_broker_metadata():
    client = MT5ReadOnlyClient(api=FakeMT5())
    client.connect()
    spec = client.symbol_specification("Volatility 75 Index")
    assert spec.volume_min == 0.001
    assert spec.trade_tick_size == 0.01
    assert spec.name == "Volatility 75 Index"
    client.close()


def test_latest_tick_has_utc_timestamp_and_computed_spread():
    client = MT5ReadOnlyClient(api=FakeMT5())
    client.connect()
    tick = client.latest_tick("Volatility 75 Index")
    assert tick["spread_price"] == pytest.approx(0.2)
    assert tick["time"].endswith("+00:00")
    client.close()


def test_rates_returns_validated_utc_ohlc_bars():
    client = MT5ReadOnlyClient(api=FakeMT5())
    client.connect()
    bars = client.rates("Volatility 75 Index", "M1", count=10)
    assert len(bars) == 1
    assert bars[0]["close"] == 101.0
    assert bars[0]["time"].endswith("+00:00")
    client.close()


def test_unsupported_timeframe_is_rejected():
    client = MT5ReadOnlyClient(api=FakeMT5())
    client.connect()
    with pytest.raises(ValueError, match="Unsupported"):
        client.rates("EURUSD", "M7")
    client.close()


def test_invalid_candle_is_rejected():
    api = FakeMT5()
    api.copy_rates_from_pos = lambda *args: [{
        "time": 1_800_000_000, "open": 100.0, "high": 98.0,
        "low": 99.0, "close": 101.0, "tick_volume": 1,
        "spread": 1, "real_volume": 0,
    }]
    client = MT5ReadOnlyClient(api=api)
    client.connect()
    with pytest.raises(MT5DataError, match="high"):
        client.rates("EURUSD", "M1")
    client.close()


def test_context_manager_closes_only_its_initialized_session():
    api = FakeMT5()
    with MT5ReadOnlyClient(api=api) as client:
        assert client.account_snapshot().is_demo
    assert api.shutdown_calls == 1


def test_client_has_no_order_execution_surface():
    client = MT5ReadOnlyClient(api=FakeMT5())
    forbidden = ("order_send", "order_modify", "order_close", "positions_close")
    assert not any(hasattr(client, name) for name in forbidden)
