import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from hybrid_trades_ai.historical_data import (
    HistoricalExportError,
    export_historical_data,
)


class FakeClient:
    def __init__(self, *, is_demo=True, bars=None):
        self.account = SimpleNamespace(
            is_demo=is_demo,
            as_dict=lambda: {
                "server": "Deriv-Demo", "currency": "USD", "is_demo": is_demo,
                "observed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self._bars = bars or [
            {"time": "2026-11-28T10:00:00+00:00", "open": 100.0, "high": 102.0,
             "low": 99.0, "close": 101.0, "tick_volume": 20, "spread": 10,
             "real_volume": 0},
            {"time": "2026-11-28T10:01:00+00:00", "open": 101.0, "high": 103.0,
             "low": 100.0, "close": 102.0, "tick_volume": 22, "spread": 11,
             "real_volume": 0},
        ]
        self.calls = []

    def account_snapshot(self):
        return self.account

    def symbol_specification(self, symbol):
        return SimpleNamespace(as_dict=lambda: {"name": symbol, "digits": 2})

    def rates(self, symbol, timeframe, *, count, start_pos):
        self.calls.append((symbol, timeframe, count, start_pos))
        return self._bars


def test_exports_completed_bars_csv_and_manifest(tmp_path):
    client = FakeClient()
    result = export_historical_data(
        client, symbols=["BTCUSD"], timeframes=["M1", "M5"],
        count=200, output_dir=tmp_path,
    )
    assert len(result["datasets"]) == 2
    assert client.calls == [
        ("BTCUSD", "M1", 200, 1), ("BTCUSD", "M5", 200, 1)
    ]
    csv_path = tmp_path / "BTCUSD_M1.csv"
    assert csv_path.exists()
    assert "2026-11-28T10:00:00+00:00" in csv_path.read_text(encoding="utf-8")
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["closed_bars_only"] is True
    assert manifest["datasets"][0]["bars_exported"] == 2
    assert manifest["datasets"][0]["symbol_specification"]["name"] == "BTCUSD"


def test_can_explicitly_include_forming_bar(tmp_path):
    client = FakeClient()
    export_historical_data(
        client, symbols=["BTCUSD"], timeframes=["M1"], output_dir=tmp_path,
        closed_bars_only=False,
    )
    assert client.calls[0][3] == 0


def test_non_demo_account_is_rejected_before_export(tmp_path):
    client = FakeClient(is_demo=False)
    with pytest.raises(HistoricalExportError, match="demo"):
        export_historical_data(
            client, symbols=["BTCUSD"], timeframes=["M1"], output_dir=tmp_path
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("bad_bars, message", [
    ([{"time": "bad"}], "missing fields"),
    ([
        {"time": "2026-11-28T10:01:00Z", "open": 100, "high": 102, "low": 99,
         "close": 101, "tick_volume": 1, "spread": 1, "real_volume": 0},
        {"time": "2026-11-28T10:00:00Z", "open": 100, "high": 102, "low": 99,
         "close": 101, "tick_volume": 1, "spread": 1, "real_volume": 0},
    ], "chronological"),
    ([
        {"time": "2026-11-28T10:00:00Z", "open": 100, "high": 98, "low": 99,
         "close": 101, "tick_volume": 1, "spread": 1, "real_volume": 0},
    ], "high is inconsistent"),
])
def test_invalid_history_is_rejected(tmp_path, bad_bars, message):
    client = FakeClient(bars=bad_bars)
    with pytest.raises(HistoricalExportError, match=message):
        export_historical_data(
            client, symbols=["BTCUSD"], timeframes=["M1"], output_dir=tmp_path
        )


@pytest.mark.parametrize("count", [0, -1, 50001, True, 1.5])
def test_invalid_count_is_rejected(tmp_path, count):
    with pytest.raises(HistoricalExportError, match="count"):
        export_historical_data(
            FakeClient(), symbols=["BTCUSD"], timeframes=["M1"],
            count=count, output_dir=tmp_path,
        )
