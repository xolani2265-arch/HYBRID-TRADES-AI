"""V5 strategy-family evaluation and conservative research router."""
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from .decision_scoring import Evidence, ScoreAssessment, ScoringConfig, score_evidence

StrategyFamily = Literal["PRICE_ACTION", "ICT_SMC", "SEVEN_FOURTEEN", "BASELINE_SCALPING"]
InstrumentClass = Literal["FOREX", "METAL", "SYNTHETIC"]
Direction = Literal["BULLISH", "BEARISH", "NEUTRAL"]
Action = Literal["BUY", "SELL", "WAIT"]

SUPPORTED_FAMILIES = {"PRICE_ACTION", "ICT_SMC", "SEVEN_FOURTEEN", "BASELINE_SCALPING"}
SUPPORTED_INSTRUMENTS = {"FOREX", "METAL", "SYNTHETIC"}


@dataclass(frozen=True)
class StrategyCandidate:
    """A detector's completed-bar candidate, not an order request."""
    strategy: str
    family: StrategyFamily
    symbol: str
    instrument_class: InstrumentClass
    timeframe: str
    direction: Direction
    observed_at: datetime
    expires_after_seconds: int
    evidence: tuple[Evidence, ...]
    validated_for_symbol: bool
    session_reference: str | None = None
    setup_id: str | None = None


@dataclass(frozen=True)
class CandidateAssessment:
    strategy: str
    family: StrategyFamily
    symbol: str
    timeframe: str
    action: Action
    direction: Direction
    score: float
    reasons: tuple[str, ...]
    score_detail: ScoreAssessment


@dataclass(frozen=True)
class RouteConfig:
    scoring: ScoringConfig = ScoringConfig()
    maximum_signal_age_seconds: int = 30
    allowed_families: tuple[str, ...] = (
        "PRICE_ACTION", "ICT_SMC", "SEVEN_FOURTEEN", "BASELINE_SCALPING"
    )
    opposing_candidate_margin: float = 0.10


@dataclass(frozen=True)
class RouteAssessment:
    action: Action
    direction: Direction
    selected: CandidateAssessment | None
    candidates: tuple[CandidateAssessment, ...]
    reasons: tuple[str, ...]

    @property
    def research_only(self) -> bool:
        return True


def _candidate_vetoes(
    candidate: StrategyCandidate, now: datetime, config: RouteConfig
) -> tuple[str, ...]:
    reasons: list[str] = []
    if candidate.family not in SUPPORTED_FAMILIES:
        reasons.append("unsupported_strategy_family")
    if candidate.instrument_class not in SUPPORTED_INSTRUMENTS:
        reasons.append("unsupported_instrument_class")
    if candidate.family not in config.allowed_families:
        reasons.append("strategy_family_disabled")
    if not candidate.validated_for_symbol:
        reasons.append("strategy_not_validated_for_symbol")
    if not candidate.symbol or not candidate.timeframe or not candidate.strategy:
        reasons.append("candidate_identity_incomplete")
    if candidate.direction not in {"BULLISH", "BEARISH"}:
        reasons.append("candidate_direction_not_actionable")
    if candidate.expires_after_seconds < 1:
        reasons.append("invalid_candidate_expiry")
    if candidate.observed_at.tzinfo is None or candidate.observed_at.utcoffset() is None:
        reasons.append("naive_candidate_timestamp")
    else:
        age = (now - candidate.observed_at).total_seconds()
        if age < -2:
            reasons.append("candidate_timestamp_in_future")
        elif age > min(candidate.expires_after_seconds, config.maximum_signal_age_seconds):
            reasons.append("candidate_stale_or_expired")
    if candidate.family == "SEVEN_FOURTEEN":
        if candidate.instrument_class != "FOREX":
            reasons.append("714_restricted_to_forex_until_separately_validated")
        if candidate.session_reference != "SAST_1300_OP":
            reasons.append("714_requires_validated_sast_1300_opening_price_window")
    return tuple(dict.fromkeys(reasons))


def evaluate_candidate(
    candidate: StrategyCandidate, now: datetime, config: RouteConfig | None = None
) -> CandidateAssessment:
    """Score one candidate after scope, freshness and eligibility gates."""
    cfg = config or RouteConfig()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    vetoes = _candidate_vetoes(candidate, now, cfg)
    scored = score_evidence(list(candidate.evidence), cfg.scoring, vetoes)
    if not vetoes and scored.action in {"BUY", "SELL"}:
        expected = "BUY" if candidate.direction == "BULLISH" else "SELL"
        if scored.action != expected:
            vetoes = ("candidate_direction_disagrees_with_scored_evidence",)
            scored = score_evidence(list(candidate.evidence), cfg.scoring, vetoes)
    return CandidateAssessment(
        strategy=candidate.strategy,
        family=candidate.family,
        symbol=candidate.symbol,
        timeframe=candidate.timeframe,
        action=scored.action,
        direction=scored.direction,
        score=scored.score,
        reasons=tuple(dict.fromkeys(vetoes + scored.reasons)),
        score_detail=scored,
    )


def route_candidates(
    candidates: list[StrategyCandidate],
    symbol: str,
    now: datetime,
    config: RouteConfig | None = None,
) -> RouteAssessment:
    """Select a strongest eligible candidate or conservatively return WAIT.

    Candidates are scored independently. Evidence from separate strategies
    is not blended as if statistically independent.
    """
    cfg = config or RouteConfig()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if cfg.maximum_signal_age_seconds < 1:
        raise ValueError("maximum_signal_age_seconds must be positive")
    if not 0 <= cfg.opposing_candidate_margin <= 1:
        raise ValueError("opposing_candidate_margin must be between 0 and 1")
    relevant = [item for item in candidates if item.symbol == symbol]
    if not relevant:
        return RouteAssessment("WAIT", "NEUTRAL", None, (), ("no_candidate_for_symbol",))
    assessments = tuple(evaluate_candidate(item, now, cfg) for item in relevant)
    eligible = [item for item in assessments if item.action in {"BUY", "SELL"}]
    if not eligible:
        return RouteAssessment(
            "WAIT", "NEUTRAL", None, assessments, ("no_eligible_strategy_candidate",)
        )
    eligible.sort(key=lambda item: item.score, reverse=True)
    best = eligible[0]
    opposing = [
        item for item in eligible
        if item.direction != best.direction
        and best.score - item.score <= cfg.opposing_candidate_margin
    ]
    if opposing:
        return RouteAssessment(
            "WAIT", "NEUTRAL", None, assessments,
            ("opposing_strategy_candidates_within_conflict_margin",),
        )
    action: Action = "BUY" if best.direction == "BULLISH" else "SELL"
    return RouteAssessment(
        action, best.direction, best, assessments,
        ("highest_scoring_eligible_strategy_selected", "research_only_not_execution_authority"),
    )
