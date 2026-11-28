# 714 Method — research implementation specification

## Source interpretation

The user supplied a summary of the Mashaya Mthethwa 714 Method. Publicly circulated descriptions vary, so this implementation records the supplied rules as a configurable research interpretation, not as an official or definitive rulebook.

## Core observation and entry sequence

1. Use South African Standard Time (Africa/Johannesburg, UTC+2) for session scheduling.
2. Observe a selected one-hour window without entering during that window.
3. Measure the window's direction from its opening price to its closing price.
4. Wait an additional 15 minutes after the observation hour (the described 15th-candle delay).
5. The baseline variant looks for an opposite-direction trade after the delay, but only when a lower-timeframe structure break confirms the reversal.
6. If the window is flat, data is incomplete, the confirmation is absent, or costs are excessive, return WAIT.
7. No signal is valid before the post-window delay has elapsed.

## Configurable session schedule (SAST)

Forex reference windows supplied by the user:
- 07:00–08:00
- 13:00–14:00
- 16:00–17:00

Additional circulated variations (17:00–18:00 and 20:00–21:00) are not enabled by default.

Synthetic reference start hours supplied by the user:
- 09:00
- 11:00
- 15:00
- 18:00
- 20:00

These synthetic hours are treated as candidate one-hour observation starts only. Their suitability may differ by Deriv synthetic instrument and must be verified with historical data. The schedule is configurable; do not assume all synthetic instruments follow one shared session pattern.

## Entry variants

The first implementation uses a conservative fade variant:
- bullish observation hour → seek SELL after delay;
- bearish observation hour → seek BUY after delay;
- require a post-window micro-structure break in the fade direction.

A future continuation variant can be tested separately. Do not silently combine or switch variants.

## Risk and exit interpretation

The supplied notes mention a 50-pip target, break-even after 20 pips and partial profit around 30 pips, but these values are not universal across Forex, metals and synthetic indices. They are deliberately NOT hardcoded. The implementation emits no broker volume and places no orders. Stop and target distances must later be normalized using actual symbol tick size/value, volatility, costs and backtest evidence.

The EA will own all final risk checks and trade management. No strategy may override account-level loss limits or the demo-only lock.

## Validation

Test each session and instrument independently. Use timezone-aware historical bars, chronological out-of-sample tests, realistic costs, and demo forward tests. Compare fade entries against continuation and no-trade baselines. Do not infer that an average move or session hour guarantees a future reversal.
