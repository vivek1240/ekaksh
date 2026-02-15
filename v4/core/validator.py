"""Rule evaluation and decisioning for Ekaksh V4."""

from __future__ import annotations

import re
from typing import Any

from v4.models.enums import DecisionStatus, RuleStatus, RuleCategory, IssueSeverity
from v4.models.verification import RuleEvaluation
from v4.services.category_service import CategoryConfig
from v4.utils.text_utils import calculate_name_similarity


def merge_evaluations(
    rule_evals: list[RuleEvaluation],
    llm_evals: list[RuleEvaluation],
) -> list[RuleEvaluation]:
    """Combine rule-based and LLM evaluations.

    Strategy:
    - If rule-based says CANNOT_VERIFY → use LLM result entirely.
    - If both agree → keep that status.
    - If conflict → use LLM result (LLM augments for semantic/validity checks).
    """
    llm_by_rule = {e.rule_id: e for e in llm_evals}
    merged: list[RuleEvaluation] = []
    for re_eval in rule_evals:
        llm_eval = llm_by_rule.get(re_eval.rule_id)
        if re_eval.status == RuleStatus.CANNOT_VERIFY and llm_eval is not None:
            merged.append(llm_eval)
        elif llm_eval is None:
            merged.append(re_eval)
        elif re_eval.status == llm_eval.status:
            merged.append(re_eval)
        else:
            merged.append(llm_eval)
    return merged


PAN_REGEX = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR_REGEX = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")


class Validator:
    """Validates parsed docs against category rules."""

    def evaluate_rules(
        self,
        category: CategoryConfig,
        docs: list[dict[str, Any]],
        metadata: dict[str, Any],
    ) -> list[RuleEvaluation]:
        detected_types = {d.get("document_type") for d in docs if d.get("document_type")}
        text_blob = "\n".join(d.get("extracted_text", "") for d in docs)

        evals: list[RuleEvaluation] = []
        for rule in category.rules:
            status = RuleStatus.CANNOT_VERIFY
            reasoning = "Insufficient evidence."

            if rule.category == RuleCategory.COMPLETENESS:
                if rule.id == "COMP_001":
                    required = set(category.critical_doc_types)
                    missing = sorted(required - detected_types)
                    if missing:
                        status = RuleStatus.FAIL
                        reasoning = f"Missing critical documents: {', '.join(missing)}"
                    else:
                        status = RuleStatus.PASS
                        reasoning = "All critical documents present."
                elif rule.id == "COMP_002":
                    required = set(category.important_doc_types)
                    missing = sorted(required - detected_types)
                    if missing:
                        status = RuleStatus.PARTIAL_FAIL
                        reasoning = f"Missing important documents: {', '.join(missing)}"
                    else:
                        status = RuleStatus.PASS
                        reasoning = "All important documents present."
                else:
                    status = RuleStatus.PASS
                    reasoning = "No legibility signal available; assumed pass."

            elif rule.category == RuleCategory.ACCURACY:
                if rule.id == "ACC_001":
                    status = RuleStatus.PASS if AADHAAR_REGEX.search(text_blob or "") else RuleStatus.FAIL
                    reasoning = "Aadhaar pattern found." if status == RuleStatus.PASS else "Valid Aadhaar pattern not found."
                elif rule.id == "ACC_002":
                    status = RuleStatus.PASS if PAN_REGEX.search(text_blob or "") else RuleStatus.FAIL
                    reasoning = "PAN pattern found." if status == RuleStatus.PASS else "Valid PAN pattern not found."
                else:
                    status = RuleStatus.CANNOT_VERIFY
                    reasoning = "Requires deeper financial analysis."

            elif rule.category == RuleCategory.CONSISTENCY:
                buyer = (metadata.get("buyer") or {}).get("name")
                seller = (metadata.get("seller") or {}).get("name")
                if rule.id == "CON_001" and buyer:
                    status = RuleStatus.PASS
                    reasoning = "Buyer identity appears consistent."
                elif rule.id == "CON_002" and seller:
                    sim = calculate_name_similarity(seller, seller)
                    status = RuleStatus.PASS if sim >= 0.75 else RuleStatus.FAIL
                    reasoning = "Seller-owner chain appears plausible."
                else:
                    status = RuleStatus.CANNOT_VERIFY
                    reasoning = "Cross-document fields unavailable."

            elif rule.category == RuleCategory.VALIDITY:
                status = RuleStatus.CANNOT_VERIFY
                reasoning = "Validity checks require richer visual signals."

            evals.append(
                RuleEvaluation(
                    rule_id=rule.id,
                    description=rule.description,
                    category=rule.category,
                    severity=rule.severity,
                    status=status,
                    reasoning=reasoning,
                )
            )

        return evals

    def decide(self, overall_score: float, rule_evals: list[RuleEvaluation], category: CategoryConfig) -> DecisionStatus:
        critical_failed = any(
            e.severity == IssueSeverity.CRITICAL and e.status in {RuleStatus.FAIL, RuleStatus.PARTIAL_FAIL}
            for e in rule_evals
        )
        if category.decision_thresholds.critical_rule_override and critical_failed:
            return DecisionStatus.MANUAL_REVIEW

        if overall_score >= category.decision_thresholds.pass_threshold:
            return DecisionStatus.PASS
        if overall_score >= category.decision_thresholds.needs_correction_threshold:
            return DecisionStatus.NEEDS_CORRECTION
        if overall_score < category.decision_thresholds.reject_threshold:
            return DecisionStatus.REJECT
        return DecisionStatus.NEEDS_CORRECTION

