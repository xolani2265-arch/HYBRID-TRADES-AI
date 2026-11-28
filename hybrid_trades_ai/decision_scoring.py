"""V4 unified, research-only strategy evidence scoring.

Scores are heuristic evidence summaries, never calibrated probabilities and
never executable trade instructions. Hard safety/data vetoes always return WAIT.
"""
from dataclasses import dataclass
from typing import Literal

Direction = Literal["BULLISH", "BEARISH", "NEUTRAL"]
Category = Literal["structure", "confirmation", "momentum", "context"]
Action = Literal["BUY", "SELL", "WAIT"]

DEFAULT_CATEGORY_WEIGHTS: dict[str, float] = {
    "structure": 0.35,
    "confirmation": 0.30,
    "momentum": 0.20,
    "context": 0.15,
}


@dataclass(frozen=True)
class Evidence:
    """One observable item of evidence from a strategy detector.

    Use the same independence_group for signals that describe substantially
    the same underlying event (for example BOS and breakout of the same swing).
    Only the strongest item in a category/group contributes.
    """

    name: str
    direction: Direction
    category: Category
    strength: float
    independence_group: str


@dataclass(frozen=True)
class ScoringConfig:
    category_weights: dict[str, float] | None = None
    minimum_score: float = 0.65
    minimum_supporting_categories: int = 2
    minimum_direction_margin: float = 0.15


@dataclass(frozen=True)
class ScoreAssessment:
    action: Action
    direction: Direction
    score: float
    bullish_score: float
    bearish_score: float
    supporting_categories: tuple[str, ...]
    conflicting_categories: tuple[str, ...]
    evidence_used: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def research_only(self) -> bool:
        return True


def score_evidence(
    evidence: list[Evidence],
    config: ScoringConfig | None = None,
    veto_reasons: tuple[str, ...] = (),
) -> ScoreAssessment:
    """Combine evidence conservatively while suppressing correlated duplicates.

    Category scores are weighted averages across configured categories, so
    missing evidence cannot inflate the result. The final score is a heuristic
    directional evidence score in [0, 1], not a win probability.
    """
    cfg = config or ScoringConfig()
    weights = dict(cfg.category_weights or DEFAULT_CATEGORY_WEIGHTS)
    if not weights or any(not key for key in weights):
        raise ValueError("category_weights must contain named categories")
    if any(not isinstance(value, (int, float)) or value <= 0 for value in weights.values()):
        raise ValueError("category weights must be positive numbers")
    if abs(sum(weights.values()) - 1.0) > 1e-6:
        raise ValueError("category weights must sum to 1")
    if not 0 <= cfg.minimum_score <= 1:
        raise ValueError("minimum_score must be between 0 and 1")
    if cfg.minimum_supporting_categories < 1:
        raise ValueError("minimum_supporting_categories must be positive")
    if not 0 <= cfg.minimum_direction_margin <= 1:
        raise ValueError("minimum_direction_margin must be between 0 and 1")

    if veto_reasons:
        return ScoreAssessment(
            "WAIT", "NEUTRAL", 0.0, 0.0, 0.0, (), (), (),
            tuple(f"veto:{reason}" for reason in veto_reasons),
        )

    selected: dict[tuple[str, str], Evidence] = {}
    for item in evidence:
        if not item.name or not item.independence_group:
            raise ValueError("evidence name and independence_group are required")
        if item.category not in weights:
            raise ValueError(f"unconfigured evidence category: {item.category}")
        if item.direction not in {"BULLISH", "BEARISH", "NEUTRAL"}:
            raise ValueError(f"invalid evidence direction: {item.direction}")
        if not 0 <= item.strength <= 1:
            raise ValueError("evidence strength must be between 0 and 1")
        if item.direction == "NEUTRAL" or item.strength == 0:
            continue
        key = (item.category, item.independence_group)
        previous = selected.get(key)
        if previous is None or item.strength > previous.strength:
            selected[key] = item

    category_direction: dict[str, Direction] = {}
    category_strength: dict[str, float] = {}
    used_names: list[str] = []
    for category in weights:
        items = [item for (cat, _), item in selected.items() if cat == category]
        bullish = max((i.strength for i in items if i.direction == "BULLISH"), default=0.0)
        bearish = max((i.strength for i in items if i.direction == "BEARISH"), default=0.0)
        if bullish > bearish:
            category_direction[category] = "BULLISH"
            category_strength[category] = bullish
        elif bearish > bullish:
            category_direction[category] = "BEARISH"
            category_strength[category] = bearish
        elif bullish > 0:
            # Equal opposing evidence in the same category cancels to neutral.
            category_direction[category] = "NEUTRAL"
            category_strength[category] = 0.0
        if bullish or bearish:
            used_names.extend(i.name for i in items)

    bullish_score = sum(
        weights[cat] * strength for cat, strength in category_strength.items()
        if category_direction[cat] == "BULLISH"
    )
    bearish_score = sum(
        weights[cat] * strength for cat, strength in category_strength.items()
        if category_direction[cat] == "BEARISH"
    )
    bullish_categories = tuple(
        cat for cat, direction in category_direction.items() if direction == "BULLISH"
    )
    bearish_categories = tuple(
        cat for cat, direction in category_direction.items() if direction == "BEARISH"
    )
    support_count = max(len(bullish_categories), len(bearish_categories))
    if bullish_score > bearish_score:
        direction: Direction = "BULLISH"
        score = bullish_score
        supporting = bullish_categories
        conflicting = bearish_categories
        margin = bullish_score - bearish_score
    elif bearish_score > bullish_score:
        direction = "BEARISH"
        score = bearish_score
        supporting = bearish_categories
        conflicting = bullish_categories
        margin = bearish_score - bullish_score
    else:
        direction = "NEUTRAL"
        score = 0.0
        supporting = ()
        conflicting = tuple(dict.fromkeys(bullish_categories + bearish_categories))
        margin = 0.0

    reasons = []
    if direction == "NEUTRAL":
        reasons.append("directional_evidence_tied_or_missing")
    if score < cfg.minimum_score:
        reasons.append("score_below_threshold")
    if support_count < cfg.minimum_supporting_categories:
        reasons.append("insufficient_independent_categories")
    if margin < cfg.minimum_direction_margin:
        reasons.append("directional_margin_too_small")

    eligible = (
        direction != "NEUTRAL"
        and score >= cfg.minimum_score
        and support_count >= cfg.minimum_supporting_categories
        and margin >= cfg.minimum_direction_margin
    )
    action: Action = "BUY" if eligible and direction == "BULLISH" else (
        "SELL" if eligible and direction == "BEARISH" else "WAIT"
    )
    if not eligible:
        direction = "NEUTRAL"
    else:
        reasons.append("research_score_thresholds_met_not_execution_authorization")

    return ScoreAssessment(
        action=action,
        direction=direction,
        score=round(score, 6),
        bullish_score=round(bullish_score, 6),
        bearish_score=round(bearish_score, 6),
        supporting_categories=supporting,
        conflicting_categories=conflicting,
        evidence_used=tuple(dict.fromkeys(used_names)),
        reasons=tuple(reasons),
    )
