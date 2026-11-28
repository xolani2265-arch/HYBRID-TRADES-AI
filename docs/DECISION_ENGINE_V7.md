# Unified Decision Engine V7 — research contract

Status: **research-only**. V7 adds a market-quality gate around the V5
strategy-family router and hardens candidate direction consistency. It does
not create orders, calculate position size, or authorize execution.

## Decision sequence

1. Strategy detectors provide completed-bar candidates through the V5
   candidate contract.
2. Each candidate is scored independently; evidence from separate strategy
   families is not merged as if independent.
3. Candidate direction must agree with the direction produced by its own
   evidence. A mismatch is vetoed.
4. Market quality is checked before the routed research classification is
   allowed through:
   - market availability;
   - verified symbol specifications;
   - explicit data age and observation timestamp freshness;
   - positive expected target distance;
   - estimated spread + commission + slippage relative to expected target.
5. Any hard veto returns WAIT. Otherwise, the V5 router result is passed
   through unchanged.

## Cost model

The initial configurable guard is:

`(spread + estimated commission + estimated slippage) / expected target`

The default maximum is 0.20. This is a conservative research default, not a
universal market rule or evidence of profitability. Commission and slippage
must be converted into the same price-distance units as spread and target.
The caller must supply realistic symbol- and account-specific estimates.

## Freshness

Both the explicit data age and the timezone-aware observation timestamp are
checked. The default maximum age is 5 seconds. Internal timestamps should be
UTC-aware; SAST (Africa/Johannesburg, UTC+2) is for user-facing reporting.
Broker server time must be converted explicitly.

## Important limitations

- The gate trusts the supplied market-quality measurements; it does not yet
  connect to MT5 or independently verify them.
- The expected target is a research estimate, not a guaranteed fill or profit.
- This cost ratio does not model market impact or nonlinear execution effects.
- No calibrated probability, positive expectancy, symbol eligibility or live
  readiness is implied.
- The MQL5 EA must independently validate account mode, symbol contract,
  volume, margin, spread/slippage, stop distance, exposure, drawdown and
  emergency-stop state. Python cannot override those controls.
- Missing, stale, malformed or unverified inputs must result in WAIT.

## Tests

Unit tests cover cost aggregation, stale/future timestamps, missing target,
market/specification availability, invalid numeric inputs, no-candidate
behaviour and candidate/evidence direction mismatch. Empirical per-symbol
validation and demo forward testing remain separate future phases.
