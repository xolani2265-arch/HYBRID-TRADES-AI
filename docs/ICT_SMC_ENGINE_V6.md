# ICT/SMC-inspired Structure Engine V6

**Status: research-only.** No order execution, trade sizing, profitability claim, or inference of institutional intent.

## Objective definitions

- **Fair Value Gap (FVG):** a three-candle non-overlap. Bullish when candle 1 high is below candle 3 low; bearish when candle 1 low is above candle 3 high. The event is knowable only after candle 3 closes.
- **Gap state:** subsequent wick overlap measures penetration. A close through the far boundary marks invalidation. The state is evaluated only through the requested `as_of_index`.
- **Liquidity pool:** at least two confirmed swing highs or lows within a supplied price tolerance. The tolerance must eventually be calibrated to each Deriv symbol's tick size and timeframe. A pool is a price cluster, not proof that stop orders exist there.
- **Pool sweep:** price wicks beyond the pool and the candle closes back inside. The event is timestamped at that candle's close.
- **Order block proxy:** the last opposing candle within a bounded lookback before an ATR-sized directional candle closes through a previously confirmed swing. Bounds are the source candle's full range. This is a testable OHLC definition, not evidence of institutional buying/selling.
- **OTE:** a 62–79% retracement zone calculated from explicitly supplied confirmed impulse anchors. It is a confluence measurement only, never a standalone entry.

## No-lookahead rules

1. FVGs are emitted at the third candle close.
2. Swing pools use only pivots confirmed before the evaluation bar.
3. Sweeps require pool confirmation strictly before the sweep candle.
4. Order blocks require a structure break and displacement visible at the same completed bar.
5. OTE anchors must be confirmed by the caller before use.
6. Historical replay must call functions with an `as_of_index` matching the bar being evaluated; never score a signal using the final full-data state.

## Important limitations

Definitions are configurable approximations of common ICT/SMC vocabulary. They do not validate the underlying trading claims. Equal highs/lows are not verified resting liquidity; gaps may be ordinary volatility; a wick rejection does not reveal participant identity. Tolerances, displacement thresholds and symbol suitability require Deriv-specific testing, realistic spread/slippage modelling and out-of-sample validation.

No component places trades. The EA's independent risk authority remains separate and is not altered by this research module.
