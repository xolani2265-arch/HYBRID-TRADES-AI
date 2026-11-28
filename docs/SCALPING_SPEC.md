# Scalping system specification

## Product decision

Scalping is the primary trading style of HYBRID TRADES AI. The system is designed to identify short-duration opportunities and manage them quickly, while remaining selective. It is not a mandate to trade constantly. WAIT is a valid and often correct decision.

## Market coverage

The first release targets Deriv MT5:
- Synthetic Indices;
- Forex;
- Metals.

The AI may discover symbols dynamically, but it must not assume one scalping setup works across all instruments. Every symbol requires current MT5 contract metadata and a strategy/instrument validation record before it can be enabled.

## Multi-timescale analysis

Use a layered approach rather than choosing one universal timeframe:
- **Execution layer:** live ticks and the current bid/ask for spread, quote freshness, entry and trade management.
- **Trigger layer:** M1 and, where data quality supports it, tick-derived bars for short-term setup confirmation.
- **Context layer:** M5 and M15 for trend, structure, volatility regime and nearby support/resistance.
- **Optional higher context:** H1 only when it adds useful context without delaying the entry excessively.

The exact timeframe combination is configurable per instrument and must be selected by validation. A closed-bar feature must not use information from a candle that had not closed at decision time. Live tick features must be timestamped and handled separately.

## Scalping setup families

All are research candidates, not assumed profitable strategies. Each must be tested independently before it can propose live demo orders.

1. **Trend pullback continuation:** establish direction from context, wait for a pullback, require renewed momentum and a defined invalidation point.
2. **Micro-range breakout:** detect compression/range boundaries, require a confirmed break and avoid chasing an extended move.
3. **Momentum burst:** measure short-horizon return, tick velocity/acceleration and volatility expansion; reject exhausted or cost-inefficient entries.
4. **Mean-reversion at extremes:** only when regime classification indicates range/mean-reverting conditions; disable during strong directional expansion.
5. **Post-spike response (Boom/Crash and other jump-like instruments):** study continuation and retracement after observed jumps. Never predict a spike as due from elapsed ticks or an average interval.
6. **Instrument-specific discrete-step research:** for Step-type instruments, measure actual transition statistics and test trend versus reversion; do not assume a guaranteed 50/50 process.

ICT/price-action concepts may be represented as objectively defined features (swing breaks, displacement, imbalance, sweep/reclaim), then tested for incremental value. Subjective chart labels must not enter the model without precise definitions.

## Entry decision

For each candidate, the decision service should:
1. verify fresh and complete data;
2. classify regime and instrument;
3. generate candidate direction/setup;
4. seek confirming and contradictory evidence;
5. estimate calibrated outcome probabilities using training data only;
6. estimate expected value after spread, commission, swap where relevant, slippage and execution uncertainty;
7. check minimum reward-to-risk and portfolio exposure constraints;
8. issue BUY, SELL or WAIT with reason codes and expiry.

A raw model confidence threshold is not sufficient. Probability calibration, expected value, sample size and out-of-sample stability must be considered.

## Cost-aware scalping

Scalping is especially sensitive to transaction costs. Do not use one universal fixed spread ceiling for all symbols. Evaluate:
- current spread relative to that symbol's recent distribution;
- spread as a fraction of expected target distance;
- commission and other applicable fees;
- expected slippage and recent execution quality;
- quote freshness and market/terminal status.

Reject the setup when costs consume too much of its estimated edge or conditions are abnormal. The EA still applies hard execution safety limits.

## Position management

The EA owns final management and must support:
- initial protective stop and target validated against symbol stop/freeze levels;
- break-even only after a tested trigger, with costs accounted for;
- trailing logic appropriate to the instrument and volatility;
- early exit on setup invalidation or opposing evidence, where explicitly specified;
- time-based exit if the expected move does not occur;
- protection against duplicate entries and repeated signal messages.

No martingale, grid recovery, averaging down or increasing risk to recover losses. Never widen a protective stop to avoid realizing a loss.

## Risk and frequency controls

Risk limits are not set by model confidence alone. Initial values must be explicitly configured and reviewed before any execution tests. Include:
- maximum risk per trade;
- maximum aggregate open risk and exposure;
- maximum simultaneous positions;
- daily/weekly drawdown stops;
- cooldown after loss streaks or abnormal execution;
- per-symbol and correlated-instrument exposure limits;
- maximum entries per symbol/time window to prevent overtrading.

The MQL5 EA enforces hard limits independently. Python cannot raise or disable them. Missing risk state means no new trade.

## Validation requirements

For each instrument and setup:
- define the hypothesis and exact entry/exit rules before testing;
- use clean tick data where available and realistic M1/M5 data otherwise;
- use chronological train/validation/test splits and walk-forward evaluation;
- prevent look-ahead, label overlap leakage and repeated test-set tuning;
- include realistic spread, commission, slippage, rejection and latency assumptions;
- compare with simple rule-based baselines;
- report expectancy, profit factor, drawdown, tail loss, trade count, exposure, turnover and uncertainty—not just win rate;
- run stress tests and then demo forward testing under real terminal conditions.

A strategy remains research-only until it passes the agreed validation gates. Demo results do not guarantee live performance.

## Performance and reliability

The first implementation should be lightweight enough for a Windows PC with limited CPU/RAM. Start with deterministic feature calculations and compact models (for example, logistic regression or gradient-boosted trees only after baseline tests). Deep learning and reinforcement learning are later research options, not initial dependencies.

If Python, the bridge or data feed fails, the EA must stop opening new trades and continue managing existing protective orders safely.
