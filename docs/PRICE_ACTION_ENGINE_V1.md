# Price Action Engine V1 — implementation contract

Status: **research-only**. This module detects observable candle structures; it does
not infer institutional intent, estimate profitability, or place orders.

## Included primitives

- Confirmed swing highs/lows using configurable left/right bars.
- BOS-style structure breaks: completed close beyond a swing already confirmed
  before the break candle.
- Wick-through / close-back-inside sweeps of previously confirmed swings.
- Directional rejection-candle shape classification. A caller must supply the
  independently defined price-level context; candle shape alone is not a trade.

## No-look-ahead rule

A pivot at bar i with right_bars=R becomes knowable only at bar i + R.
The confirmation_index is explicit. Structure breaks and sweeps ignore pivots
whose confirmation index is the current bar or later. Backtests must timestamp
signals at the confirmation/break bar, never at the historical pivot bar.

## Deliberately not included yet

Support/resistance zones, BOS/CHoCH trend state, breakout-retest state machine,
ATR-normalized displacement, FVG/OB, scoring, probability estimates and routing.
These will be separate, tested increments rather than bundled assumptions.

## Validation gates

1. Unit tests for pivot confirmation, no-look-ahead, break and sweep definitions.
2. Add chronological data validation (duplicate/out-of-order timestamps and gaps).
3. Test parameter sensitivity and compare against simple baselines.
4. Backtest with bid/ask spread, commission, slippage and realistic fill assumptions.
5. Use chronological holdout and walk-forward tests before Deriv demo forward testing.

No result from this module should be interpreted as a profitable signal by itself.
