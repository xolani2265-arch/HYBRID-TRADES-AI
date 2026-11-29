
"""Deterministic account-risk gate for adaptive multi-entry strategies.

This module calculates a cash risk budget only. It does not calculate broker
volume, submit orders, or authorize live trading.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from math import isfinite

from hybrid_trades_ai.risk_state import (
    RiskStateError,
    RiskStateStore,
    period_keys,
)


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
    """Current account and candidate facts supplied by the caller."""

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


def _require_number(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, not a boolean or other type")
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")


def _require_integer(name: str, value: object) -> None:
    if type(value) is not int:
        raise ValueError(f"{name} must be an integer")


def _require_boolean(name: str, value: object) -> None:
    if type(value) is not bool:
        raise ValueError(f"{name} must be a boolean")


def _validate_config(config: RiskConfig) -> None:
    if not isinstance(config, RiskConfig):
        raise ValueError("config must be a RiskConfig instance")

    fraction_names = (
        "max_risk_per_entry_pct",
        "single_engine_max_risk_pct",
        "max_combined_open_risk_pct",
        "daily_loss_limit_pct",
        "weekly_loss_limit_pct",
    )

    for name in fraction_names:
        value = getattr(config, name)
        _require_number(name, value)
        if not 0 < value <= 1:
            raise ValueError("risk percentages must be in (0, 1]")

    if config.single_engine_max_risk_pct > config.max_risk_per_entry_pct:
        raise ValueError("single-engine risk cap cannot exceed per-entry risk cap")

    _require_integer("max_open_positions", config.max_open_positions)
    if config.max_open_positions < 1:
        raise ValueError("max_open_positions must be at least 1")

    _require_number("daily_profit_target_usd", config.daily_profit_target_usd)
    if config.daily_profit_target_usd <= 0:
        raise ValueError("daily_profit_target_usd must be positive")


def _validate_request(request: RiskRequest) -> None:
    if not isinstance(request, RiskRequest):
        raise ValueError("request must be a RiskRequest instance")

    money_fields = (
        "equity",
        "daily_start_equity",
        "weekly_start_equity",
        "daily_net_pnl",
        "weekly_net_pnl",
        "open_risk_cash",
    )

    for name in money_fields:
        _require_number(name, getattr(request, name))

    for name in ("equity", "daily_start_equity", "weekly_start_equity"):
        if getattr(request, name) <= 0:
            raise ValueError(f"{name} must be positive")

    if request.open_risk_cash < 0:
        raise ValueError("open_risk_cash cannot be negative")

    _require_integer("open_position_count", request.open_position_count)
    _require_integer("consensus_count", request.consensus_count)

    if request.open_position_count < 0 or request.consensus_count < 0:
        raise ValueError("position and consensus counts cannot be negative")

    _require_boolean("market_safety_passed", request.market_safety_passed)
    _require_boolean(
        "single_engine_strict_confirmation",
        request.single_engine_strict_confirmation,
    )
    _require_boolean("duplicate_setup", request.duplicate_setup)


def evaluate_risk(
    request: RiskRequest, config: RiskConfig | None = None
) -> RiskAssessment:
    """Return an entry risk budget, failing closed on any safety veto.

    Two or more agreeing engines qualify for the consensus pathway. A single
    engine requires explicit stricter confirmation and receives the lower cap.
    The controller never increases risk because more engines agree.
    """
    cfg = RiskConfig() if config is None else config

    _validate_config(cfg)
    _validate_request(request)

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


def _blocked_assessment(reason: str, remaining_cash: float = 0.0) -> RiskAssessment:
    """Return a zero-risk denial for a persistent-state safety failure."""
    return RiskAssessment(
        allowed=False,
        approved_risk_cash=0.0,
        approved_risk_pct=0.0,
        remaining_open_risk_cash=remaining_cash,
        reasons=(reason,),
    )


def evaluate_risk_with_persistent_state(
    request: RiskRequest,
    state_store: RiskStateStore,
    now: datetime,
    config: RiskConfig | None = None,
) -> RiskAssessment:
    """Evaluate risk only when the persistent account state is trustworthy.

    The persistent state is authoritative for daily/weekly starting equity
    and realized P&L. Missing, invalid, stale or locked state fails closed.

    This is a research-only approval calculation, not an order authorization.
    """
    cfg = RiskConfig() if config is None else config

    _validate_config(cfg)
    _validate_request(request)

    if not isinstance(state_store, RiskStateStore):
        raise ValueError("state_store must be a RiskStateStore instance")

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")

    remaining_cash = max(
        0.0,
        request.equity * cfg.max_combined_open_risk_pct
        - request.open_risk_cash,
    )

    try:
        state = state_store.load()
    except RiskStateError:
        return _blocked_assessment(
            "persistent_risk_state_unavailable",
            remaining_cash,
        )

    current_daily_period, current_weekly_period = period_keys(now)

    if (
        state.daily_period != current_daily_period
        or state.weekly_period != current_weekly_period
    ):
        return _blocked_assessment(
            "persistent_risk_state_period_stale",
            remaining_cash,
        )

    if state.recovery_locked:
        return _blocked_assessment(
            "persistent_recovery_lock_active",
            remaining_cash,
        )

    if state.daily_locked:
        return _blocked_assessment(
            "persistent_daily_lock_active",
            remaining_cash,
        )

    if state.weekly_locked:
        return _blocked_assessment(
            "persistent_weekly_lock_active",
            remaining_cash,
        )

    # Do not trust caller-supplied daily/weekly ledger values.
    # Use the validated persistent account state instead.
    authoritative_request = replace(
        request,
        daily_start_equity=state.daily_start_equity,
        weekly_start_equity=state.weekly_start_equity,
        daily_net_pnl=state.daily_net_pnl,
        weekly_net_pnl=state.weekly_net_pnl,
    )

    return evaluate_risk(authoritative_request, cfg)
