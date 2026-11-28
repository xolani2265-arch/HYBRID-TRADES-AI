# Strategy Research Framework — Price Action, ICT, SMC and Baselines

## Purpose and status

This document defines candidate strategy families for HYBRID TRADES AI. It is a research backlog and test-design document, not a claim that any method is profitable. All candidates remain research-only until rules are precise, tested on Deriv data, and approved for a demo execution trial. The system's MQL5 EA remains the independent risk and execution authority.

Primary system context:
- Deriv MT5 only in the initial release: Synthetic Indices, Forex and Metals.
- Scalping focus: M1 entry triggers with M5/M15 context where the test supports it.
- Python evaluates strategies; the EA independently validates and executes demo orders only.
- WAIT is a valid and expected outcome.
- Do not claim access to institutional orders, bank positions or hidden liquidity. Chart patterns are observable price/volume proxies, not proof of who traded.

## 1. Classical price action

Price action should be the first interpretable baseline family because its events can be defined directly from OHLC data.

### Candidate setups

1. **Swing structure / trend**
   - Define swing highs and lows with a fixed left/right pivot window.
   - Bullish structure: successive confirmed higher highs and higher lows.
   - Bearish structure: successive confirmed lower lows and lower highs.
   - A pivot is not confirmed until the required right-side bars have closed; never use future bars in a live signal.

2. **Break of structure (BOS)**
   - A completed candle closes beyond the last confirmed swing high (bullish) or swing low (bearish).
   - Require a minimum displacement relative to ATR and optionally a close-location threshold.
   - A wick-only penetration is not a confirmed close-break.

3. **Break and retest**
   - Confirm a close beyond a pre-defined support/resistance or swing level.
   - Wait for price to return to a tolerance band around that level.
   - Require a completed rejection/continuation candle or lower-timeframe structure confirmation.
   - Invalidate if price closes back through the level by a configured buffer.

4. **False breakout / liquidity-style sweep**
   - Price trades beyond a confirmed prior swing high/low, then closes back inside the prior range within a bounded number of bars.
   - This is a measurable failed-break event. It does not prove that stop orders were deliberately hunted.
   - Test reversal and continuation outcomes separately; do not assume every sweep reverses.

5. **Candlestick rejection**
   - Define pin-bar / rejection candle using wick-to-body ratio, close location and minimum total range relative to ATR.
   - Only score it at a pre-defined level or after a defined sweep; avoid treating every pin bar as a signal.

6. **Range breakout**
   - Define a range using a fixed rolling window and an ATR-normalized width.
   - Trigger only on a completed close outside the range, with optional retest.
   - Filter low-volatility compression and abnormal transaction costs.

## 2. ICT / SMC concepts to operationalize

ICT (Inner Circle Trader) and SMC (Smart Money Concepts) use overlapping terminology. For this project, implement observable chart definitions, not the unverified narrative that a detected pattern reveals institutional intent.

### Candidate components

- **Liquidity reference levels:** prior confirmed swing highs/lows, equal highs/lows within a tolerance, previous day high/low, and explicitly configured session highs/lows.
- **Liquidity sweep:** a wick or trade beyond one of those levels followed by a close back inside within a fixed bar window.
- **BOS / CHoCH / MSS:** define as a completed close through a previously confirmed structural pivot. Keep the labels distinct in documentation but use one deterministic pivot engine underneath. Specify whether a break agrees with or changes the preceding structure.
- **Fair Value Gap (FVG):** three-candle imbalance. Bullish candidate when candle 3 low is above candle 1 high; bearish candidate when candle 3 high is below candle 1 low. Store zone boundaries and creation time; do not mark it tradable until candle 3 is complete. Define fill/mitigation by actual overlap with the zone.
- **Order block (OB):** a configurable last opposing candle before a qualifying displacement and structural break. Require a measurable displacement threshold and subsequent close-break; do not label every opposite candle an order block. Store the exact candle range and invalidation.
- **Breaker / mitigation blocks:** defer until OB definitions and base FVG/sweep tests are stable. These labels have inconsistent community definitions.
- **OTE / Fibonacci retracement:** test only as a separate retracement-location filter with fixed swing-selection rules. It must not be selected retrospectively after seeing the outcome.
- **Time windows / kill zones:** represent as optional SAST or explicitly converted market-local time filters. Do not assume New York session times equal SAST; daylight-saving changes require timezone-aware conversion.

### ICT/SMC candidate sequence

A candidate sequence to test—not a guaranteed setup—is:
1. Define directional context from M5/M15 confirmed structure.
2. Identify a pre-existing liquidity reference.
3. Detect a sweep or a confirmed breakout event.
4. Require a displacement close and structural shift in the intended direction.
5. Wait for retracement into a precisely defined FVG or OB zone.
6. Require a completed M1 trigger candle and cost/risk checks.
7. Reject if the zone is invalidated, signal is stale, or reward after costs is insufficient.

Run each component independently and in ablation tests. Determine whether FVG, OB, sweep, structure or time filters add value beyond a simple breakout/retest baseline.

## 3. Other strategy families worth comparing

- **Trend pullback:** EMA/structure trend filter plus pullback to a defined moving-average or swing zone and momentum resumption.
- **Momentum burst / volatility expansion:** ATR or realized-volatility compression followed by a close-break and expansion confirmation.
- **Opening-range breakout:** define instrument-specific observation range, breakout close and retest. 714 remains its own module and must not be silently merged with generic opening-range rules.
- **Mean reversion / range reversal:** only in statistically identified range regimes; fade extremes after a defined rejection and avoid strong-trend regimes.
- **Wyckoff-inspired range analysis:** encode range boundaries, spring/upthrust-like false breaks and subsequent confirmation. Keep subjective accumulation/distribution labels out until operational definitions exist.
- **Volume/tick activity filter:** use MT5 tick volume only as broker-feed activity data unless true exchange volume is available. Never call it institutional order flow.
- **Multi-timeframe confluence:** M5/M15 context with M1 execution; test each timeframe combination and avoid redundant correlated votes.

## 4. Deriv-specific cautions

- Discover symbols from the connected Deriv MT5 terminal and read each symbol's actual contract/tick/volume/trading specifications.
- Synthetic Indices are broker-generated products. Do not assume exchange order books, centralized volume, news reactions or institutional liquidity mechanics apply to them.
- Validate each synthetic symbol separately. A setup validated on one index does not automatically transfer to another.
- Forex and metals have different spreads, trading hours, liquidity conditions and pip/tick conventions.
- Use bid/ask-aware prices, spread, commissions where applicable, slippage and execution delays in backtests.
- If true tick history is unavailable, state the limitation; do not present bar-based simulations as tick-accurate.

## 5. Evaluation protocol

For every candidate strategy and symbol:
1. Freeze the rule definitions and parameters before the test.
2. Use timestamped, chronologically ordered data; prevent look-ahead and survivorship leakage.
3. Split by time into train/development, validation and untouched holdout periods.
4. Include realistic spread, commissions, slippage, swap/financing if applicable and rejected/partial order scenarios.
5. Report trade count, expectancy after costs, profit factor, maximum drawdown, average win/loss, win rate, exposure, turnover, adverse/favourable excursion and stability by regime/session.
6. Compare against no-trade, simple trend and simple breakout baselines.
7. Use walk-forward and parameter-sensitivity tests; penalize strategies that only work at one narrow parameter setting.
8. Run ablation tests to determine whether each ICT/SMC feature adds incremental value.
9. Test out-of-sample and then forward-test on Deriv demo.
10. Do not promote a strategy based on win rate alone or a small sample.

Academic evidence is mixed and market-specific. One published intraday study of 7,846 technical rules on 5-minute SPDR data found no statistically significant profitable rule families after correcting for data-snooping bias. This is not a direct test of Deriv or these specific rule variants, but it is a strong reason to account for costs, multiple testing and out-of-sample performance.

## 6. Development order

Recommended research sequence:
1. Data integrity and symbol metadata.
2. Classical price-action primitives: pivots, structure, support/resistance, breakout, retest, false break.
3. Baseline trend-pullback, range-reversal and volatility-breakout models.
4. ICT/SMC primitives: liquidity references, sweep, displacement, MSS/BOS, FVG and objective OB.
5. 714 method as a separate time/opening-price strategy.
6. Strategy router and conflict resolution.
7. Backtest, walk-forward, demo forward test and failure-mode validation.

No strategy module may place orders. Only the EA can execute, and it must enforce demo-only operation and all risk limits independently.

## Sources and further reading

- Investopedia, [An Introduction to Price Action Trading Strategies](https://www.investopedia.com/articles/active-trading/110714/introduction-price-action-trading-strategies.asp) — broad price-action overview.
- PriceAction.com, [Support and Resistance Levels Trading Strategy](https://priceaction.com/price-action-university/strategies/support-resistance-levels/) — swing levels, polarity changes and price-action confirmation.
- Alpha Capital Group, [Smart Money Concepts (SMC): Order Blocks Explained](https://alphacapitalgroup.uk/resources/smart-money-concepts) — practitioner-oriented overview of structure, liquidity, order blocks and FVGs; not evidence of profitability.
- Fong et al., [Does intraday technical analysis in the U.S. equity market have value?](https://www.sciencedirect.com/science/article/abs/pii/S0927539807000588) — empirical study finding no robust significant profitability among tested intraday rule families after data-snooping adjustment in its SPDR sample.
- Qi and colleagues, [Technical Trading-Rule Profitability, Data Snooping, and Reality Check: Evidence from the Foreign Exchange Market](https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=788013) — FX-specific research on data-snooping-adjusted trading-rule evaluation.

Sources describe concepts and research contexts; they do not validate these strategies on Deriv products.
