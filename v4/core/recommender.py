"""Recommendation generation from failed rule evaluations."""

from __future__ import annotations

from typing import Any

from v4.models.enums import RuleStatus, FixDifficulty
from v4.models.verification import Recommendation, RuleEvaluation


class Recommender:
    def generate(self, rule_evals: list[RuleEvaluation]) -> tuple[list[Recommendation], dict[str, Any]]:
        recs: list[Recommendation] = []
        for i, e in enumerate(rule_evals, start=1):
            if e.status not in {RuleStatus.FAIL, RuleStatus.PARTIAL_FAIL}:
                continue
            # Use human-readable rule description as title; reasoning as detail
            recs.append(
                Recommendation(
                    id=f"REC_{i:03d}",
                    priority=e.severity,
                    rule_id=e.rule_id,
                    category=e.category,
                    title=e.description,
                    description=e.reasoning or e.description,
                    action_required="Please review the flagged documents and upload corrected copies.",
                    documents_affected=[],
                    fix_difficulty=FixDifficulty.MODERATE,
                )
            )
        summary = {
            "total_recommendations": len(recs),
            "critical_count": sum(1 for r in recs if r.priority.value == "critical"),
            "high_count": sum(1 for r in recs if r.priority.value == "high"),
            "medium_count": sum(1 for r in recs if r.priority.value == "medium"),
            "low_count": sum(1 for r in recs if r.priority.value == "low"),
            "estimated_fix_time": "1-3 days" if recs else "no action needed",
        }
        return recs, summary

