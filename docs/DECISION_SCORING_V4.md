# Unified Decision Scoring V4 — research contract

Status: **research-only**. This layer combines outputs from independent
strategy detectors into a transparent evidence summary. It does not calculate
a calibrated win probability, place orders, size positions or authorize EA
execution.

## Evidence categories

| Category | Default weight | Examples |
|---|---:|---|
| Structure | 0.35 | Confirmed HH/HL or LH/LL; BOS/CHoCH context |
| Confirmation | 0.30 | Breakout/retest hold; confirmed close beyond level |
| Momentum | 0.20 | ATR displacement; independently measured momentum |
| Context | 0.15 | M5/M15 structure agreement or other validated regime context |

Weights sum to 1.0. A category contributes at most its configured weight.
Missing evidence contributes zero. Evidence strengths are bounded from 0 to 1
and are analyst-defined heuristic strengths, not probabilities.

## Correlation control

Every evidence item has an `independence_group`. Signals describing the same
underlying market event should share a group. Within each category/group, only
the strongest item contributes. This reduces obvious double-counting, but does
not prove statistical independence. Cross-category correlations still require
empirical testing.

## Decision gates

The default configuration requires:
- heuristic directional score >= 0.65;
- evidence from at least two directional categories;
- directional score margin >= 0.15 over opposing evidence;
- no hard veto reasons.

Any hard veto (for example stale data, invalid symbol metadata, abnormal
transaction costs, bridge failure or disabled demo state) returns WAIT
regardless of evidence strength. A directional score that fails a threshold
also returns WAIT.

The returned BUY/SELL label is a research classification only. It is not an
execution command or permission to connect this module to the EA.

## Integration and validation rules

1. Feed this module only completed, timestamp-aligned detector outputs.
2. Preserve the source event timestamp and symbol/timeframe in upstream logs.
3. Use a shared independence group for BOS and breakout labels caused by the
   same swing break; do not count them as independent confirmations.
4. Keep cost, freshness, symbol eligibility and risk controls as hard vetoes,
   not positive score bonuses.
5. Evaluate threshold sensitivity, ablation, correlation, chronological
   holdouts and walk-forward stability by Deriv instrument and timeframe.
6. Calibrate probabilities separately on out-of-sample labelled outcomes
   before exposing any probability field. Until then, this score is not a
   probability or win-rate estimate.

Run the test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
