# Consensus & Execution Policy

**Status:** Approved user requirement; research/demo implementation only. Not validated for live use.
**Safety:** Demo-only. This policy does not authorize live trading.

## 1. Directional consensus
- When **two or more valid strategy engines independently agree** on BUY or SELL for the same instrument and actionable setup, the system should take the **immediate execution pathway**.
- “Immediate” means no unnecessary waiting for extra indicators or engines after the signal is actionable. Mandatory safety, risk, data-quality, and execution checks always run first.
- Count distinct strategy engines only; correlated signals or multiple features within one engine must not be treated as independent votes.
- Signals must be current, actionable, and aligned on the same instrument and direction. Prevent duplicate/repeated orders for the same setup.
- If valid engines signal opposing directions, **WAIT / NO TRADE** (no entry). Do not resolve conflict by letting risk controls be bypassed.

## 2. Single-engine trades
- A signal from only one engine may be considered, but only with strict higher-quality setup criteria and additional confirmation.
- Proposed initial single-engine risk cap: **0.25% of account equity per trade**, subject to testing and risk-controller approval.
- Require stricter setup quality, confirmation, acceptable reward/risk, market quality, and no strong higher-timeframe contradiction.
- If the setup fails any requirement, WAIT / NO TRADE.

## 3. Proposed consensus risk tiers (not yet validated)
These are starting hypotheses for demo validation, not live settings:
- 1 engine: up to 0.25%, only with strict single-engine requirements.
- 2 engines: proposed 0.50% maximum.
- 3 engines: proposed 0.75% maximum.
- 4 or more engines: proposed 1.00% maximum.
- Risk must be reduced when volatility, stop distance, costs, or total exposure warrant it. Do not automatically increase risk simply because engines agree.
- Engine correlation must be considered; consensus is not a calibrated probability of success.

## 4. Risk controller authority (non-negotiable)
- The deterministic risk controller and execution safety layer have final veto authority; no strategy, AI model, or consensus can override it.
- Fail closed: if risk/exposure checks, data freshness, symbol specifications, connection/bridge health, order validation, or safety verification fail or are uncertain, do not enter.
- Demo-only operation remains mandatory. No live trading authorization is implied.
- No martingale, grid recovery, revenge trading, loss-chasing, or unsafe stacking.
- Mandatory valid stop-loss and broker-compatible order constraints; enforce account/day/week drawdown, exposure, position count, costs, market availability and duplicate-order controls.

## 5. Audit logging
Record for every candidate, accepted or rejected:
- instrument, timestamp (UTC internally; SAST/Africa-Johannesburg in user-facing reports), direction, signal/setup identifier;
- each engine's vote, validity, evidence/rationale, and confirmation status;
- consensus count, conflict state, and decision (BUY/SELL candidate, WAIT, veto/reject);
- market-quality checks and veto reason(s);
- intended and actual risk, sizing, entry, SL, TP, costs and execution response when execution exists;
- trade outcome, realized costs, P/L and R-multiple; preserve modifications, rejections and exit rationale.

## 6. Decision pseudocode (conceptual)
```
collect current valid votes for instrument and setup
if opposing valid directions exist:
    WAIT
else if >= 2 distinct valid engines agree:
    fast_path = true
    run all mandatory risk and execution safety checks
    if every check passes: execute immediately
    else: veto / WAIT
else if exactly 1 valid engine:
    require strict setup quality and additional confirmation
    cap proposed risk at 0.25% (or lower risk-controller limit)
    run all mandatory safety checks
    if every check passes: execute
    else: veto / WAIT
else:
    WAIT
```

## 7. Validation before promotion
Implement unit tests for consensus, conflict, single-engine stricter requirements, risk caps, duplicate/stale signals, and risk veto priority. Backtest consensus and single-engine cohorts separately; compare expectancy, profit factor, drawdown, costs, sample size, out-of-sample and walk-forward results. Forward-demo-test before any readiness review. Do not advertise accuracy or profitability until supported by results.

## 8. User-approved behavior
The user wants the system to be responsive when at least two engines agree, but disciplined when only one engine signals. Consensus speeds the pathway; it never bypasses risk management.
