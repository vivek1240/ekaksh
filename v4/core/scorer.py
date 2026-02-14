"""Score computation for Ekaksh V4."""

from __future__ import annotations

from v4.models.enums import RuleCategory, RuleStatus
from v4.models.verification import ScoreDetail, RuleEvaluation
from v4.services.category_service import CategoryConfig


def _status_to_score(status: RuleStatus) -> float:
    return {
        RuleStatus.PASS: 1.0,
        RuleStatus.PARTIAL_FAIL: 0.5,
        RuleStatus.FAIL: 0.0,
        RuleStatus.CANNOT_VERIFY: 0.4,
    }[status]


class Scorer:
    def _category_score(self, evals: list[RuleEvaluation], cat: RuleCategory, fallback: float = 0.8) -> ScoreDetail:
        group = [e for e in evals if e.category == cat]
        if not group:
            return ScoreDetail(score=fallback, reasoning=f"No {cat.value} rules defined.", rules_evaluated=[])
        vals = [_status_to_score(e.status) for e in group]
        score = round(sum(vals) / len(vals), 3)
        return ScoreDetail(
            score=score,
            reasoning=f"{cat.value.title()} from {len(group)} rules.",
            rules_evaluated=[f"{e.rule_id}: {e.status.value}" for e in group],
        )

    def compute_scores(self, category: CategoryConfig, evals: list[RuleEvaluation]) -> dict[str, ScoreDetail | float | str]:
        completeness = self._category_score(evals, RuleCategory.COMPLETENESS)
        accuracy = self._category_score(evals, RuleCategory.ACCURACY)
        consistency = self._category_score(evals, RuleCategory.CONSISTENCY)
        validity = self._category_score(evals, RuleCategory.VALIDITY)

        overall = round(
            category.scoring.completeness_weight * completeness.score
            + category.scoring.accuracy_weight * accuracy.score
            + category.scoring.consistency_weight * consistency.score
            + category.scoring.validity_weight * validity.score,
            3,
        )
        confidence = round(
            max(0.1, min(1.0, (completeness.score + accuracy.score + consistency.score + validity.score) / 4)),
            3,
        )
        return {
            "completeness": completeness,
            "accuracy": accuracy,
            "consistency": consistency,
            "validity": validity,
            "confidence": ScoreDetail(
                score=confidence,
                reasoning="Confidence inferred from extraction and rule evaluability.",
                rules_evaluated=[],
            ),
            "overall_score": overall,
            "overall_reasoning": "Weighted linear combination of score components.",
        }

