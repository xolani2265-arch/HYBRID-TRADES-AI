# Adaptive Risk Controller V11

**Status:** Initial deterministic risk-budget implementation; demo validation required.
**Mode:** Research/risk-budget only. This module does not place, modify, or close orders and does not enable live trading.

## Approved starting limits

| Control | Initial value |
|---|---:|
| Account design balance | $10 |
| Risk cap per consensus entry | 0.50% of current equity |
| Single-engine risk cap | 0.25%, with strict extra confirmation |
| Combined open stop-loss risk | 2.00% of current equity |
| Maximum simultaneous positions | 5 |
| Daily loss stop | 2.00% of starting daily equity |
| Weekly loss stop | 5.00% of starting weekly equity |
| Hard daily net-profit stop | $50 USD |

These are proposed demo-validation settings, not evidence of profitability or a live-trading recommendation.

## Adaptive five-entry allocation

The five-position limit is a maximum count, not permission to risk 0.5% on every position. Every new entry receives the smaller of:
- its per-entry cap (0.50% for two or more valid agreeing engines; 0.25% for a strictly confirmed single-engine signal); and
- the remaining portion of the 2.00% combined open-risk budget.

Example on $10 equity:
- Per-entry consensus cap: $0.05.
- Combined open-risk cap: $0.20.
- If existing positions already risk $0.18 to their stop losses, the next entry can risk at most $0.02.
- If the remaining budget is zero, reject the entry even if fewer than five positions are open.

Engine agreement never increases the cap. Correlated signals must not be counted as independent engines.

## Daily and weekly stops

- Daily loss is measured against equity at the start of the SAST trading day. Stop new entries when net daily P&L, including floating P&L where available and known costs, reaches or breaches -2% of that starting equity.
- Weekly loss is measured against equity at the start of the configured trading week. Stop new entries at or below -5%.
- The $50 hard daily target is a fixed USD lockout threshold, not a required return or forecast. Stop new entries when net daily P&L reaches +$50.
- Lockout state must persist across MT5/Python restarts and use an explicit SAST trading-day/week boundary. A restart must not reset the limits.
- Existing positions require a separate protective-position policy. A risk lockout must not blindly close positions at an arbitrary price; protect/manage them using validated stop and emergency rules.

## Fail-closed requirements

Reject new entries for stale/duplicate signals, opposing or absent consensus, failed market/execution safety, invalid equity or P&L data, exhausted combined risk budget, daily/weekly stop, profit lockout, or maximum position count.

The approved cash risk is a sizing budget only. A later broker-aware sizing layer must convert it to volume using the actual symbol tick size/value, contract size, volume min/max/step, stop distance, and account currency. If the broker minimum volume exceeds the approved cash risk, skip the trade. Never round volume upward beyond the risk budget.

## Not implemented here

- No MT5 order submission, modification, or closing.
- No persistence/database lockout store yet.
- No broker-specific lot-size calculation.
- No live-account authorization.
- No claim that a $50 daily return from a $10 account is realistic or sustainable.

## Validation

Run the full pytest suite locally. Add integration tests for persistent SAST daily/weekly lockouts and broker-specific volume sizing before connecting this controller to any execution pathway.
