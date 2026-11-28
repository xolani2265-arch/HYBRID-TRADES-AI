# 714 Method — research implementation specification

## Source and confidence

Primary source reviewed: the user-supplied video, **“714METHOD EXPLAINED | KIMBERLY”**, published by the 714 Method Official Page on 26 February 2026: https://www.youtube.com/watch?v=-4WTI7TVkag

This document records what the presenter explains in that video. It is a research interpretation, not an official machine-readable rulebook. The presenter explicitly says he has not calculated a verified probability or guaranteed win rate for the method.

## Core concept

The method is presented as a study of specific price action at specific times and prices. The opening price (OP) is the central reference, described by the presenter as a dealing/execution price. The strategy observes how price behaves relative to that level and looks for a retest and subsequent move. It is not simply a generic indicator-based reversal strategy.

## Primary Forex window (SAST)

The presenter identifies 13:00–14:00 South African Standard Time (Africa/Johannesburg, UTC+2) as the most important daily window in this explanation.

1. At 13:00, mark the opening price of the observation period.
2. Observe price behaviour from 13:00 to 14:00; do not chase moves during the observation period.
3. At 14:00, assess what happened relative to the opening price and look for a valid execution scenario.
4. Wait for the relevant retest/price-action behaviour. A clock time alone is not an entry signal.

Other session times circulated elsewhere (including 07:00–08:00 and 16:00–17:00) are not confirmed as equivalent by this video. Keep them disabled until separately sourced and tested.

## Three execution scenarios described in the video

The presenter describes three timing variations:

- **Early:** price moves away from the opening price, retests it and resumes the move before the 14:00 execution time.
- **On-time:** the retest/continuation opportunity develops around the 14:00 execution time.
- **Delayed:** the expected retest has not yet occurred at 14:00; wait for price to return to the opening price rather than chasing the move.

The opening-price retest is central to the explanation. The presenter illustrates both bullish and bearish continuation examples and also explains that a change of direction can bring price back to the opening price before a move in the opposite direction.

## Immediate reversals and directional change

The video discusses immediate reversals: after several days or a period of movement in one direction, the market can change direction unexpectedly and reprice around the opening price. Therefore:
- Do not assume yesterday's direction must continue.
- Do not hard-code “bullish observation always means sell” or “bearish observation always means buy”.
- Classify the observed price path and the actual retest/response at the OP.
- Require an explicit, testable confirmation rule before any strategy signal is produced.
- If the behaviour is ambiguous or the retest/confirmation is absent, return WAIT.

The video does not provide a fully formal, unambiguous algorithm for every reversal pattern. Those rules must be specified as hypotheses and tested, not represented as verified teachings.

## Target and risk notes

The presenter mentions looking for a 50-pip move and then leaving the market. The video emphasizes reasonable lot sizing, avoiding greed, accepting losses and not increasing size after winning streaks.

A 50-pip target is not portable without a precise instrument-specific pip/tick definition. Do not hard-code it across Forex, metals and Deriv synthetic indices. The presenter does not establish a universal stop-loss formula, fixed risk percentage, or independently verified win rate in this video. These must not be invented.

All future risk sizing and order protection remain under the MQL5 EA's independent controls. This module remains research-only; it cannot place orders or override account-level limits.

## Implementation status and next work

The earlier generic 60-minute observation plus 15-minute delay/fade implementation is not a faithful representation of this video and must not be treated as the definitive 714 rules. Refactor it around:
- the 13:00 SAST opening-price observation;
- a 13:00–14:00 observation window;
- early, on-time and delayed retest scenarios;
- explicit continuation versus immediate-reversal classification;
- bounded signal expiry and completed-bar-only evaluation;
- instrument-specific price units and cost filters.

Other session windows and synthetic-index adaptations require separate evidence. Do not assume that the Forex session rules transfer unchanged to Deriv Synthetic Indices.

## Validation requirements

Test the scenarios separately by symbol and date using chronological historical data, realistic spread/commission/slippage, out-of-sample evaluation and demo forward testing. Report sample size, expectancy after costs, drawdown, trade frequency, adverse/favourable excursion and stability across market regimes. Compare against simple baselines and a no-trade baseline. No profitability or probability claim is allowed without evidence.
