# Price Action Engine V3 — implementation contract

Status: **research-only**. V3 adds objective market-structure state, BOS/CHoCH
labels, post-break follow-through checks and a conservative multi-timeframe
alignment summary. It does not generate executable orders or claim a strategy
has positive expectancy.

## Components

- **Market structure state:** bullish requires the latest two confirmed swing
  highs and lows to form higher highs and higher lows. Bearish requires lower
  highs and lower lows. All other combinations are neutral.
- **BOS / CHoCH:** a break in the direction of the prior classified trend is
  labelled BOS; a break against it is labelled CHoCH; breaks with no established
  directional structure are labelled INITIAL_BREAK.
- **Follow-through:** after a structure break, the configured number of later
  candle closes must remain beyond the broken level, and the final close must
  clear it by a minimum ATR fraction. Results are timestamped at the final
  confirmation bar. Insufficient future bars remain UNCONFIRMED.
- **Multi-timeframe alignment:** reports directional alignment only when all
  supplied timeframes agree and none are neutral. Mixed or incomplete structure
  returns NEUTRAL rather than forcing a bias.

## Interpretation cautions

- BOS and CHoCH are operational labels over confirmed swing structure, not
  universal market definitions and not proof of institutional order flow.
- The structure classifier uses confirmed pivots; it will necessarily lag
  turning points. That lag is intentional to avoid look-ahead bias.
- Follow-through is a post-event filter. It cannot be used at the original
  breakout bar; a backtest must timestamp it at confirmation_index.
- A failed follow-through is a failed close-hold test, not proof that every
  breakout was a false breakout. Thresholds require instrument/timeframe
  calibration.
- Multi-timeframe alignment is a descriptive filter, not an entry signal.
- Do not mix timeframes with incompatible bar timestamps or use unfinished bars.

## Validation

Run the full suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

All event timestamps must be respected in backtests. Test chronological
out-of-sample data with realistic spread, commission, slippage and fills before
considering Deriv demo integration. The module remains disconnected from MT5
execution.
