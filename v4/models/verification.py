"""Verification result models for Ekaksh V4."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from v4.models.enums import DecisionStatus, IssueSeverity, FixDifficulty, RuleStatus, RuleCategory
from v4.models.tracking import ApplicationUsageSummary


class RuleEvaluation(BaseModel):
    rule_id: str
    description: str
    category: RuleCategory
    severity: IssueSeverity
    status: RuleStatus
    reasoning: str = ""


class ScoreDetail(BaseModel):
    score: float
    reasoning: str
    rules_evaluated: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    id: str
    priority: IssueSeverity
    rule_id: str
    category: RuleCategory
    title: str
    description: str
    action_required: str
    documents_affected: list[str] = Field(default_factory=list)
    fix_difficulty: FixDifficulty = FixDifficulty.MODERATE


class VerificationResult(BaseModel):
    application_id: str
    verification_id: str
    timestamp: datetime
    processing_time_ms: int
    application_type: str

    decision: DecisionStatus
    decision_reasoning: str

    completeness: ScoreDetail
    accuracy: ScoreDetail
    consistency: ScoreDetail
    validity: ScoreDetail
    confidence: ScoreDetail
    overall_score: float
    overall_reasoning: str

    metadata_extracted: dict[str, Any] = Field(default_factory=dict)

    documents_detected: list[str] = Field(default_factory=list)
    documents_missing_critical: list[str] = Field(default_factory=list)
    documents_missing_important: list[str] = Field(default_factory=list)
    documents_missing_recommended: list[str] = Field(default_factory=list)

    recommendations: list[Recommendation] = Field(default_factory=list)
    recommendation_summary: dict[str, Any] = Field(default_factory=dict)

    usage: ApplicationUsageSummary = Field(default_factory=lambda: ApplicationUsageSummary(application_id=""))

