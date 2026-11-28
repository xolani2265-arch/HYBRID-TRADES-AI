"""Deterministic account-risk gate for adaptive multi-entry strategies.

This module calculates a cash risk budget only. It does not calculate broker
volume, submit orders, or authorize live trading.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class RiskConfig:
    """Initial demo-validation limits, expressed as equity fractions."""

    max_risk_per_entry_pct: float = 0.005
    single_engine_max_risk_pct: float = 0.0025
    max_combined_open_risk_pct: float = 0.02
    daily_loss_limit_pct: float = 0.02
    weekly_loss_limit_pct: float = 0.05
    max_open_positions: int = 5
    daily_profit_target_usd: float = 50.0


@dataclass(frozen=True)
class RiskRequest:
    """Current account and candidate facts supplied by the caller.

    P&L values are net of known costs and include floating P&L where available.
    Open risk is the sum of cash at risk to the current stop losses, not margin.
    """

    equity: float
    daily_start_equity: float
    weekly_start_equity: float
    daily_net_pnl: float
    weekly_net_pnl: float
    open_risk_cash: float
    open_position_count: int
    consensus_count: int
    market_safety_passed: bool
    single_engine_strict_confirmation: bool = False
    duplicate_setup: bool = False


@dataclass(frozen=True)
class RiskAssessment:
    """Risk decision and maximum cash risk allowed for one new entry."""

    allowed: bool
    approved_risk_cash: float
    approved_risk_pct: float
    remaining_open_risk_cash: float
    reasons: tuple[str, ...]

    @property
    def research_only(self) -> bool:
        return True


def _validate_config(config: RiskConfig) -> None:
    fractions = (
        config.max_risk_per_entry_pct,
        config.single_engine_max_risk_pct,
        config.max_combined_open_risk_pct,
        config.daily_loss_limit_pct,
        config.weekly_loss_limit_pct,
    )
    if any(not isfinite(value) or not 0 < value <= 1 for value in fractions):
        raise ValueError("risk percentages must be finite fractions in (0, 1]")
    if config.single_engine_max_risk_pct > config.max_risk_per_entry_pct:
        raise ValueError("single-engine risk cap cannot exceed per-entry risk cap")
    if config.max_open_positions < 1:
        raise ValueError("max_open_positions must be at least 1")
    if not isfinite(config.daily_profit_target_usd) or config.daily_profit_target_usd <= 0:
        raise ValueError("daily_profit_target_usd must be finite and positive")


def evaluate_risk(
    request: RiskRequest, config: RiskConfig | None = None
) -> RiskAssessment:
    """Return an entry risk budget, failing closed on any safety veto.

    Two or more agreeing engines qualify for the consensus pathway. A single
    engine requires explicit stricter confirmation and receives the lower cap.
    The controller never increases risk because more engines agree.
    """
    cfg = config or RiskConfig()
    _validate_config(cfg)

    money_values = (
        request.equity,
        request.daily_start_equity,
        request.weekly_start_equity,
        request.daily_net_pnl,
        request.weekly_net_pnl,
        request.open_risk_cash,
    )
    if any(not isfinite(value) for value in money_values):
        raise ValueError("account and P&L values must be finite")
    if request.equity <= 0 or request.daily_start_equity <= 0 or request.weekly_start_equity <= 0:
        raise ValueError("equity and period starting equity must be positive")
    if request.open_risk_cash < 0:
        raise ValueError("open_risk_cash cannot be negative")
    if request.open_position_count < 0 or request.consensus_count < 0:
        raise ValueError("position and consensus counts cannot be negative")

    reasons: list[str] = []
    if not request.market_safety_passed:
        reasons.append("market_or_execution_safety_veto")
    if request.duplicate_setup:
        reasons.append("duplicate_setup")
    if request.open_position_count >= cfg.max_open_positions:
        reasons.append("maximum_open_positions_reached")
    if request.daily_net_pnl >= cfg.daily_profit_target_usd:
        reasons.append("daily_profit_target_reached")
    daily_loss_cash = request.daily_start_equity * cfg.daily_loss_limit_pct
    if request.daily_net_pnl <= -daily_loss_cash:
        reasons.append("daily_loss_limit_reached")
    weekly_loss_cash = request.weekly_start_equity * cfg.weekly_loss_limit_pct
    if request.weekly_net_pnl <= -weekly_loss_cash:
        reasons.append("weekly_loss_limit_reached")

    if request.consensus_count == 0:
        reasons.append("no_valid_engine_consensus")
        entry_cap_pct = 0.0
    elif request.consensus_count == 1:
        if not request.single_engine_strict_confirmation:
            reasons.append("single_engine_requires_strict_confirmation")
        entry_cap_pct = cfg.single_engine_max_risk_pct
    else:
        entry_cap_pct = cfg.max_risk_per_entry_pct

    combined_cap_cash = request.equity * cfg.max_combined_open_risk_pct
    remaining_cash = max(0.0, combined_cap_cash - request.open_risk_cash)
    entry_cap_cash = request.equity * entry_cap_pct
    approved_cash = min(entry_cap_cash, remaining_cash)
    if approved_cash <= 0:
        reasons.append("combined_open_risk_budget_exhausted")

    if reasons:
        return RiskAssessment(
            False, 0.0, 0.0, remaining_cash, tuple(dict.fromkeys(reasons))
        )

    return RiskAssessment(
        True,
        approved_cash,
        approved_cash / request.equity,
        remaining_cash,
        ("risk_budget_approved_not_an_order_authorization",),
    )
