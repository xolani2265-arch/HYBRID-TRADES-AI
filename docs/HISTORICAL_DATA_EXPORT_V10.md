# V10 — Deriv historical data export (demo-only, read-only)

## Purpose

V10 adds a repeatable export path from the already-connected Deriv MT5 terminal
to local CSV files for offline strategy research. It does not place, modify or
close trades and does not add an order API.

## Safety and data rules

- The export function requires an account snapshot confirmed as demo.
- The CLI uses the V8 read-only connector with require_demo=True.
- Completed candles are exported by default using MT5 start_pos=1, excluding
  the currently forming bar. The optional flag to include the forming bar is
  for diagnostics only and should not be used in strategy training/backtests.
- Each dataset is checked for required columns, valid UTC timestamps, unique
  chronological order, finite positive OHLC values, internally consistent
  highs/lows and non-negative volume/spread fields.
- Broker symbol specifications are included in the manifest; contract and
  tick properties must not be assumed to be identical across instruments.
- No account login identifier or credentials are exported.

## Default research basket

The CLI defaults to the instruments already smoke-tested on the user's Deriv
demo terminal: BTCUSD, Volatility 75 Index and Volatility 100 (1s) Index.
Timeframes: M1, M5, M15 and H1. Default history: 200 completed bars per
symbol/timeframe. This is a small connectivity/export check, not enough
history for a reliable strategy conclusion.

## Run from the repository root (PowerShell)

~~~powershell
.\.venv\Scripts\python.exe -m hybrid_trades_ai.historical_data
~~~

Optional larger export, after checking available disk space and terminal history:

~~~powershell
.\.venv\Scripts\python.exe -m hybrid_trades_ai.historical_data --count 5000
~~~

Custom selection:

~~~powershell
.\.venv\Scripts\python.exe -m hybrid_trades_ai.historical_data --symbols BTCUSD "Volatility 75 Index" --timeframes M1 M5 M15 H1 --count 2000 --output-dir data/historical
~~~

## Output

- One CSV per symbol/timeframe, named SYMBOL_TIMEFRAME.csv.
- manifest.json records export time in UTC, demo account context, closed-bar
  setting, requested count, exported count, first/last bar times and symbol
  specifications.
- Output defaults to data/historical/; this directory should remain local
  and should not be committed if it contains large market datasets.

## Acceptance checks

1. Unit tests confirm demo-only enforcement, closed-bar offset, CSV/manifest
   output and rejection of malformed/out-of-order candles.
2. Local smoke test exports the three known-good symbols over M1/M5/M15/H1.
3. Inspect the manifest and CSV timestamps; confirm all bars are completed.
4. Re-run the full test suite before committing.

## Limitations

The MT5 rates API returns OHLC bars, not historical bid/ask tick-by-tick fills.
MT5's candle spread field is not a substitute for a full historical quote
stream or measured slippage/commission. V9's fixed price-unit cost model must
be calibrated separately by symbol and timeframe. A 200-bar sample is only a
smoke test. No strategy profitability or live readiness is implied.
