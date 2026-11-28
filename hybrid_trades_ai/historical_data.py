"""V10 demo-only MT5 historical candle export pipeline.

Exports completed OHLC bars and broker symbol metadata for offline research.
This module is read-only: it has no order execution surface.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable

import pandas as pd

from .mt5_connector import MT5ReadOnlyClient

BAR_COLUMNS = (
    "time", "open", "high", "low", "close",
    "tick_volume", "spread", "real_volume",
)


class HistoricalExportError(ValueError):
    """Raised when requested historical data cannot be safely exported."""


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("._")
    if not cleaned:
        raise HistoricalExportError("symbol/timeframe produces an empty filename")
    return cleaned


def _validate_bars(bars: Iterable[dict[str, Any]], symbol: str, timeframe: str) -> pd.DataFrame:
    frame = pd.DataFrame(list(bars))
    missing = set(BAR_COLUMNS).difference(frame.columns)
    if missing:
        raise HistoricalExportError(f"{symbol} {timeframe}: missing fields {sorted(missing)}")
    if frame.empty:
        raise HistoricalExportError(f"{symbol} {timeframe}: no candle data returned")

    parsed = pd.to_datetime(frame["time"], utc=True, errors="coerce")
    if parsed.isna().any():
        raise HistoricalExportError(f"{symbol} {timeframe}: invalid candle timestamp")
    if parsed.duplicated().any() or not parsed.is_monotonic_increasing:
        raise HistoricalExportError(
            f"{symbol} {timeframe}: timestamps must be unique and chronological"
        )
    frame["time"] = parsed.map(lambda value: value.isoformat())

    numeric = ["open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    for column in numeric:
        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any() or not all(math.isfinite(float(value)) for value in values):
            raise HistoricalExportError(f"{symbol} {timeframe}: invalid {column} values")
        frame[column] = values

    prices = frame[["open", "high", "low", "close"]]
    if (prices <= 0).any().any():
        raise HistoricalExportError(f"{symbol} {timeframe}: OHLC prices must be positive")
    if (frame["high"] < prices.max(axis=1)).any():
        raise HistoricalExportError(f"{symbol} {timeframe}: candle high is inconsistent")
    if (frame["low"] > prices.min(axis=1)).any():
        raise HistoricalExportError(f"{symbol} {timeframe}: candle low is inconsistent")
    if (frame[["tick_volume", "spread", "real_volume"]] < 0).any().any():
        raise HistoricalExportError(f"{symbol} {timeframe}: volume/spread cannot be negative")
    return frame.loc[:, list(BAR_COLUMNS)].copy()


def export_historical_data(
    client: MT5ReadOnlyClient,
    *,
    symbols: Iterable[str],
    timeframes: Iterable[str],
    count: int = 200,
    output_dir: str | Path = "data/historical",
    closed_bars_only: bool = True,
) -> dict[str, Any]:
    """Export a bounded set of MT5 candles and a metadata manifest.

    The client must already be connected. Demo account confirmation is mandatory.
    With closed_bars_only=True, MT5 start_pos=1 excludes the forming candle.
    """
    symbol_list = list(dict.fromkeys(str(item).strip() for item in symbols))
    timeframe_list = list(dict.fromkeys(str(item).strip().upper() for item in timeframes))
    if not symbol_list or any(not item for item in symbol_list):
        raise HistoricalExportError("at least one non-empty symbol is required")
    if not timeframe_list or any(not item for item in timeframe_list):
        raise HistoricalExportError("at least one non-empty timeframe is required")
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 50000:
        raise HistoricalExportError("count must be an integer between 1 and 50000")

    account = client.account_snapshot()
    if not account.is_demo:
        raise HistoricalExportError("historical export is locked to confirmed demo accounts")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "account": account.as_dict(),
        "closed_bars_only": closed_bars_only,
        "requested_count_per_dataset": count,
        "datasets": [],
    }

    for symbol in symbol_list:
        specification = client.symbol_specification(symbol).as_dict()
        for timeframe in timeframe_list:
            bars = client.rates(
                symbol, timeframe, count=count, start_pos=1 if closed_bars_only else 0
            )
            frame = _validate_bars(bars, symbol, timeframe)
            filename = f"{_safe_name(symbol)}_{_safe_name(timeframe)}.csv"
            target = destination / filename
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", suffix=".tmp",
                dir=destination, delete=False,
            ) as temporary:
                temp_path = Path(temporary.name)
                frame.to_csv(temporary, index=False)
            temp_path.replace(target)

            manifest["datasets"].append({
                "symbol": symbol,
                "timeframe": timeframe,
                "file": filename,
                "bars_exported": len(frame),
                "first_bar_utc": frame["time"].iloc[0],
                "last_bar_utc": frame["time"].iloc[-1],
                "symbol_specification": specification,
            })

    manifest_path = destination / "manifest.json"
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".tmp", dir=destination, delete=False
    ) as temporary:
        json.dump(manifest, temporary, indent=2, ensure_ascii=False)
        temporary.write("\n")
        temp_manifest = Path(temporary.name)
    temp_manifest.replace(manifest_path)
    manifest["manifest_file"] = str(manifest_path)
    return manifest


def main() -> None:
    """Small CLI suitable for the initial Deriv demo research basket."""
    import argparse

    parser = argparse.ArgumentParser(description="Export Deriv MT5 historical candles (demo only)")
    parser.add_argument("--symbols", nargs="+", default=[
        "BTCUSD", "Volatility 75 Index", "Volatility 100 (1s) Index"
    ])
    parser.add_argument("--timeframes", nargs="+", default=["M1", "M5", "M15", "H1"])
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--output-dir", default="data/historical")
    parser.add_argument(
        "--include-forming-bar", action="store_true",
        help="include the current, potentially incomplete candle (not recommended)",
    )
    args = parser.parse_args()

    with MT5ReadOnlyClient(require_demo=True) as client:
        result = export_historical_data(
            client,
            symbols=args.symbols,
            timeframes=args.timeframes,
            count=args.count,
            output_dir=args.output_dir,
            closed_bars_only=not args.include_forming_bar,
        )
    print(f"EXPORTED {len(result['datasets'])} datasets to {args.output_dir}")
    for dataset in result["datasets"]:
        print(
            f"{dataset['symbol']} {dataset['timeframe']}: "
            f"{dataset['bars_exported']} bars "
            f"({dataset['first_bar_utc']} -> {dataset['last_bar_utc']})"
        )


if __name__ == "__main__":
    main()
