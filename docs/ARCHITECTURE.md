# Architecture and trust boundaries

## Components

### 1. MQL5 execution agent
Owns broker-facing actions and final authority over:
- account and symbol validation;
- order volume normalization and margin checks;
- stop-loss and take-profit validation;
- maximum position and exposure limits;
- daily/weekly drawdown circuit breakers;
- order submission, modification and closure;
- safe operation when Python or the bridge is unavailable.

The EA must reject malformed, stale, duplicated or unauthorized instructions. It must not accept a Python instruction that weakens local safety settings.

### 2. Python research and decision services
Own:
- MT5 data ingestion and normalization;
- symbol metadata registry;
- feature generation;
- strategy research and evaluation;
- regime classification;
- candidate scoring and calibrated probability estimates;
- expected-value and transaction-cost analysis;
- strategy health and model-drift monitoring;
- audit logs and reports.

Python proposes a candidate action. It does not have final authority to bypass EA risk controls.

### 3. Bridge
The bridge is a local process boundary. Before enabling orders it must provide:
- explicit message schemas and protocol version;
- request IDs and idempotency;
- timestamps and maximum signal age;
- heartbeat and health checks;
- bounded timeouts and reconnect behaviour;
- authentication or local access restriction;
- structured acknowledgements and audit logging.

The initial integration milestone is read-only. Order messages remain disabled until the bridge contract and EA safeguards are tested.

## Data flow

1. MT5 terminal exposes account, symbol specifications and market data.
2. Python ingests and validates data.
3. Feature and strategy services produce candidate assessments.
4. Decision service applies evidence, cost, conflict and portfolio checks.
5. A candidate action is sent to the EA only in the demo execution phase.
6. EA validates the instruction independently and returns an acknowledgement.
7. Both sides record the decision and actual execution outcome.

## Fail-safe behaviour

- Python unavailable: EA manages existing protective orders; no new entries.
- Bridge disconnected or heartbeat stale: no new entries.
- Stale or out-of-order market data: no new entries.
- Unknown symbol or incomplete contract metadata: no new entries.
- Invalid volume, stops, margin or trade mode: reject order.
- Risk state unavailable: reject order.
- Emergency stop: EA blocks new entries and follows explicitly configured position-management policy.

## Research integrity

Use chronological splits and walk-forward evaluation. Prevent look-ahead leakage, overlapping-label leakage and survivorship/selection bias. Include realistic spread, commission, swap where applicable, slippage and execution rejection assumptions. Compare models against simple baselines. Record sample size and uncertainty; never promote based on win rate alone.

## Instrument policy

Discover instruments dynamically, but do not assume all Deriv symbols share the same tick size, contract size, price precision, trading schedule, spread behaviour or strategy suitability. Each symbol requires a validated specification record and an approved strategy mapping.

## Time handling

Store canonical timestamps in timezone-aware UTC. Convert to Africa/Johannesburg for user-facing schedules and reports. Record broker timestamps and conversion assumptions explicitly.
