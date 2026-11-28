# Strategy Evaluation and Routing V5 — research contract

Status: **research-only**. V5 provides a common candidate contract and a
conservative router for outputs from Price Action, ICT/SMC, the 714 method and
the baseline scalping family. It does not implement missing detectors, invent
setups, place orders or authorize execution.

## Candidate contract

Every detector must submit a completed-bar candidate containing:
- strategy family and strategy name;
- exact Deriv symbol and instrument class;
- timeframe and bullish/bearish direction;
- timezone-aware observation timestamp and bounded expiry;
- typed V4 evidence with explicit independence groups;
- an explicit validated-for-symbol flag;
- optional strategy-specific scope metadata.

A candidate is rejected when its symbol scope is unvalidated, its timestamp is
naive/future/stale, its family is disabled, its identity is incomplete or its
direction is not actionable. Missing or invalid state means WAIT.

## Strategy families and boundaries

- **PRICE_ACTION:** confirmed swings, BOS/CHoCH, displacement, false breaks and
  breakout/retest. Use V1–V3 event definitions and preserve event timing.
- **ICT_SMC:** detectors must provide observable events such as a defined sweep,
  completed displacement, FVG/OB boundaries and invalidation. Labels do not
  imply institutional intent. This router does not create ICT/SMC signals.
- **SEVEN_FOURTEEN:** separate time/opening-price method. The reviewed source
  supports the Forex 13:00–14:00 SAST window and the 13:00 opening-price
  reference. The router rejects synthetic instruments and any other session
  reference until separately researched and validated. A clock time alone is
  never an entry.
- **BASELINE_SCALPING:** existing deterministic M1/M5/M15 baseline. Its own
  freshness, cost and data checks must be preserved.

The 714 gate is intentionally narrow. Do not infer that the video proves a
profitable edge or that the same time window applies to synthetic indices.

## Routing logic

1. Evaluate each strategy candidate independently with V4 evidence scoring.
2. Apply scope, freshness, family enablement and strategy-validation vetoes.
3. Keep each strategy's score separate; do not blend evidence from separate
   strategies as though they were statistically independent.
4. Select the highest-scoring eligible candidate only when no eligible
   opposing candidate is within the configured conflict margin.
5. Return WAIT when there is no candidate, no eligible candidate or a close
   directional conflict.

The selected BUY/SELL is a research classification only. It is not an order
request. The EA's independent demo lock, account risk, symbol contract checks,
spread/slippage checks, SL/TP validation and emergency stop remain mandatory.

## Validation still required

- Unit tests for scope, expiry, conflicting candidates and no-candidate paths.
- Chronological detector outputs with completed-bar timestamps.
- Per-symbol/per-timeframe backtests with costs and execution assumptions.
- Ablations to determine whether ICT/SMC and 714 add value beyond PA and the
  baseline.
- Out-of-sample and walk-forward evaluation; avoid tuning to the holdout.
- Demo forward testing after a separate EA/bridge safety review.

A candidate being selected by this router is not evidence of positive
expectancy, a calibrated win probability or live readiness.
