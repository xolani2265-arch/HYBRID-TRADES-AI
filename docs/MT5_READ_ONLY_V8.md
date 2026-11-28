# V8 — Deriv MT5 read-only data connector

## Goal

Connect Python to an already-running, manually logged-in Deriv MT5 terminal and read account state, symbol discovery, broker symbol specifications, current ticks and historical OHLC bars. V8 does not send, modify or close orders.

## Safety boundary

- `MT5ReadOnlyClient` exposes no order execution methods.
- It never calls `mt5.login()` and never accepts account passwords.
- Demo account mode is required by default. An account not confirmed as demo is rejected.
- The account snapshot deliberately omits the account login identifier.
- The client only shuts down a terminal session that it initialized itself.
- Symbol discovery does not auto-select symbols or change Market Watch state.
- All returned timestamps are timezone-aware UTC.
- MT5 broker symbol properties are read dynamically; no universal tick size, lot size or contract size is assumed.

This is a read-only Python connector, not a guarantee that other programs or the MT5 terminal cannot trade. Keep AutoTrading disabled during this phase.

## Install

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[mt5,dev]"
```

The official MetaTrader5 Python package is Windows-only and must be compatible with the installed MT5 terminal and Python architecture/version.

## Prepare MT5

1. Install and open Deriv MT5 on the Windows PC.
2. Log in manually to a Deriv demo account.
3. Confirm the terminal is connected and market quotes are updating.
4. Keep the terminal's AutoTrading button disabled for this read-only milestone.
5. Do not paste account passwords, investor passwords or API secrets into source files or chat.

## Basic read-only smoke test

Create a temporary file named `check_mt5_readonly.py` in the repository root:

```python
from hybrid_trades_ai.mt5_connector import MT5ReadOnlyClient

with MT5ReadOnlyClient() as mt5:
    print("ACCOUNT:", mt5.account_snapshot().as_dict())
    symbols = mt5.list_symbols(visible_only=True)
    print("VISIBLE SYMBOL COUNT:", len(symbols))
    print("FIRST SYMBOLS:", symbols[:20])

    if symbols:
        symbol = symbols[0]
        print("SPEC:", mt5.symbol_specification(symbol).as_dict())
        print("TICK:", mt5.latest_tick(symbol))
        print("M1 BARS:", mt5.rates(symbol, "M1", count=5))
```

Run:

```powershell
.\.venv\Scripts\python.exe check_mt5_readonly.py
```

Do not assume the first visible symbol is suitable for a strategy. This test only verifies data access.

## Supported read operations

- Account snapshot: server, currency, trade mode, demo flag, balance, equity and margin fields.
- Symbol discovery: all broker symbols or visible symbols only.
- Symbol specification: digits, point, tick size/value, contract size, volume limits/step, stop/freeze levels and trade mode.
- Latest tick: bid, ask, last, volume, UTC timestamp and calculated spread.
- Historical rates: validated OHLC, tick volume, spread and real volume with UTC timestamps.

Timeframe names are mapped to the installed MT5 Python package constants (for example M1, M5, M15, H1, D1).

## Acceptance checks

- Connects to a manually logged-in Deriv demo terminal.
- Rejects a non-demo account by default.
- Reports a useful error when MT5 is unavailable or disconnected.
- Reads broker-discovered symbols and their live contract metadata.
- Reads tick and candle data with valid UTC timestamps.
- Rejects missing, malformed or inconsistent OHLC data.
- Does not place, modify or close trades.
- Existing V1–V7 research tests remain green.

## Not included yet

No strategy is automatically enabled by this connector. It does not infer synthetic index categories from symbol names, estimate profitability, subscribe to every tick, run a backtest, communicate with an EA, or submit any order. Those are separate milestones after data integrity is verified.
