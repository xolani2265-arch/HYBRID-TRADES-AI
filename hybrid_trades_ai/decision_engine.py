
"""Market-quality and persistent-risk gates around the research strategy router.

This module returns research classifications and risk-budget assessments only.
It does not calculate broker volume, submit orders, or authorize execution.
"""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite

from .risk_controller import (
    RiskAssessment,
    RiskConfig,
    RiskRequest,
    evaluate_risk_with_persistent_state,
)
from .risk_state import RiskStateStore
from .strategy_router import (
    RouteAssessment,
    RouteConfig,
    StrategyCandidate,
    route_candidates,
)


@dataclass(frozen=True)
class MarketQuality:
    """Market/terminal facts measured at one timezone-aware observation time."""
    observed_at: datetime
    data_age_seconds: float
    spread_price: float
    commission_price: float
    slippage_estimate_price: float
    expected_target_price: float
    market_available: bool
    symbol_specifications_valid: bool


@dataclass(frozen=True)
class MarketGateConfig:
    maximum_data_age_seconds: float = 5.0
    maximum_cost_to_target_ratio: float = 0.20


@dataclass(frozen=True)
class DecisionGateAssessment:
    route: RouteAssessment
    action: str
    direction: str
    estimated_cost_price: float
    cost_to_target_ratio: float | None
    reasons: tuple[str, ...]

    @property
    def research_only(self) -> bool:
        return True


@dataclass(frozen=True)
class RiskAwareDecisionAssessment:
    """Combined research decision and persistent account-risk assessment."""
    market_decision: DecisionGateAssessment
    risk: RiskAssessment
    action: str
    direction: str
    reasons: tuple[str, ...]

    @property
    def research_only(self) -> bool:
        return True


def evaluate_market_decision(
    candidates: list[StrategyCandidate],
    symbol: str,
    now: datetime,
    quality: MarketQuality,
    route_config: RouteConfig | None = None,
    gate_config: MarketGateConfig | None = None,
) -> DecisionGateAssessment:
    """Apply market-data, instrument-specification and transaction-cost vetoes."""
    cfg = gate_config or MarketGateConfig()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if quality.observed_at.tzinfo is None or quality.observed_at.utcoffset() is None:
        raise ValueError("market observation timestamp must be timezone-aware")
    if cfg.maximum_data_age_seconds <= 0:
        raise ValueError("maximum_data_age_seconds must be positive")
    if not 0 < cfg.maximum_cost_to_target_ratio <= 1:
        raise ValueError("maximum_cost_to_target_ratio must be in (0, 1]")
    values = (
        quality.data_age_seconds, quality.spread_price,
        quality.commission_price, quality.slippage_estimate_price,
        quality.expected_target_price,
    )
    if any(not isfinite(v) or v < 0 for v in values):
        raise ValueError("market quality values must be finite and non-negative")

    estimated_cost = (
        quality.spread_price + quality.commission_price
        + quality.slippage_estimate_price
    )
    ratio = (
        estimated_cost / quality.expected_target_price
        if quality.expected_target_price > 0 else None
    )
    reasons: list[str] = []
    age_from_timestamp = (now - quality.observed_at).total_seconds()
    if not quality.market_available:
        reasons.append("market_unavailable")
    if not quality.symbol_specifications_valid:
        reasons.append("symbol_specifications_unverified")
    if quality.data_age_seconds > cfg.maximum_data_age_seconds:
        reasons.append("market_data_stale")
    if age_from_timestamp < -2:
        reasons.append("market_timestamp_in_future")
    elif age_from_timestamp > cfg.maximum_data_age_seconds:
        reasons.append("market_observation_stale")
    if quality.expected_target_price <= 0:
        reasons.append("expected_target_missing_or_invalid")
    elif ratio is not None and ratio > cfg.maximum_cost_to_target_ratio:
        reasons.append("transaction_cost_exceeds_target_budget")

    route = route_candidates(candidates, symbol, now, route_config)
    if reasons:
        return DecisionGateAssessment(
            route, "WAIT", "NEUTRAL", estimated_cost, ratio,
            tuple(dict.fromkeys(reasons + ["market_quality_veto_research_only"])),
        )
    return DecisionGateAssessment(
        route, route.action, route.direction, estimated_cost, ratio,
        route.reasons,
    )


def evaluate_market_decision_with_risk(
    candidates: list[StrategyCandidate],
    symbol: str,
    now: datetime,
    quality: MarketQuality,
    risk_request: RiskRequest,
    state_store: RiskStateStore,
    route_config: RouteConfig | None = None,
    gate_config: MarketGateConfig | None = None,
    risk_config: RiskConfig | None = None,
) -> RiskAwareDecisionAssessment:
    """Apply market and strategy gates, then persistent account-risk controls.

    The caller must supply current account equity, open risk, open positions,
    and candidate consensus facts in risk_request. Persistent daily/weekly
    starting equity and realized P&L are loaded by the risk controller.

    This remains a research-only decision. An allowed risk assessment is not
    an order instruction or execution authorization.
    """
    market_decision = evaluate_market_decision(
        candidates=candidates,
        symbol=symbol,
        now=now,
        quality=quality,
        route_config=route_config,
        gate_config=gate_config,
    )

    if market_decision.action not in {"BUY", "SELL"}:
        risk = RiskAssessment(
            allowed=False,
            approved_risk_cash=0.0,
            approved_risk_pct=0.0,
            remaining_open_risk_cash=0.0,
            reasons=("market_or_strategy_decision_not_actionable",),
        )
        return RiskAwareDecisionAssessment(
            market_decision=market_decision,
            risk=risk,
            action="WAIT",
            direction="NEUTRAL",
            reasons=tuple(dict.fromkeys(
                market_decision.reasons + risk.reasons
            )),
        )

    risk = evaluate_risk_with_persistent_state(
        request=risk_request,
        state_store=state_store,
        now=now,
        config=risk_config,
    )

    if not risk.allowed:
        return RiskAwareDecisionAssessment(
            market_decision=market_decision,
            risk=risk,
            action="WAIT",
            direction="NEUTRAL",
            reasons=tuple(dict.fromkeys(
                market_decision.reasons
                + risk.reasons
                + ("persistent_account_risk_veto_research_only",)
            )),
        )

    return RiskAwareDecisionAssessment(
        market_decision=market_decision,
        risk=risk,
        action=market_decision.action,
        direction=market_decision.direction,
        reasons=tuple(dict.fromkeys(
            market_decision.reasons
            + risk.reasons
            + ("risk_checked_research_signal_not_execution_authority",)
        )),
    )
