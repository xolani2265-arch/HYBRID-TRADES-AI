# V9 — Causal Price Action Backtest (research-only)

## Scope

V9 introduces a first chronological breakout/retest research backtester. It is
not connected to MT5 order execution and does not send orders. The first pass
uses OHLC candles and explicit price-unit transaction-cost assumptions.

## Signal definition

1. A swing high/low is eligible only after all configured right-side
   confirmation candles have closed.
2. A bullish breakout requires a completed candle opening at/below and closing
   above a confirmed swing high. A bearish breakout is the inverse.
3. The first later touch of the swing level within an ATR-scaled tolerance is
   evaluated. A bullish retest must close above the level; bearish must close
   below. A failed first retest ends that setup.
4. A setup expires after `maximum_wait_bars`.

The detector processes bars chronologically. It does not use pivots before
their confirmation index.

## Backtest assumptions

- Signal is known at the retest candle close.
- Entry is simulated at the next candle open; no same-close fill assumption.
- Stop is beyond the retest candle extreme by an ATR buffer.
- Target is a fixed multiple of initial price risk.
- Only one simulated position is active at a time.
- If stop and target are both touched in one OHLC candle, stop is assumed first.
- Costs are deducted in price units: one full spread, two one-way slippage
  allowances and round-trip commission. These are explicit assumptions, not
  measured historical fills.
- If data ends before stop/target, the position is marked at the final close.

## Reported metrics

Trade count, win rate, expectancy in R, profit factor, maximum drawdown in R,
net PnL in price units, skipped signals, and per-trade entry/exit details.

## Important limitations

This first implementation is a controlled baseline, not a full production
backtester. Fixed costs are not a substitute for historical bid/ask and
execution records. OHLC data cannot reveal the order in which stop and target
were reached inside a candle; stop-first is a conservative convention.
Signals from the same pivot and overlapping positions are simplified. No
parameter has been optimized or validated for profitability.

Before any strategy comparison:
- use a chronological development/validation/holdout split;
- calibrate cost assumptions by symbol and timeframe;
- include sufficient history and multiple market regimes;
- compare against no-trade and simple baselines;
- report sensitivity to pivot, ATR, retest and target parameters;
- never promote based on win rate alone.

Run tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Demo-only safety is unchanged. No live trading is enabled.
