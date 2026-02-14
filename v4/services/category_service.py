"""Ekaksh V4 — Category configuration service.

Auto-discovers YAML files in the categories directory and provides
typed access to rules, metadata schemas, scoring weights, and
decision thresholds per application category.
"""

from __future__ import annotations

import yaml
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from v4.config.settings import settings
from v4.models.enums import IssueSeverity, RuleCategory


# ---------------------------------------------------------------------------
# Pydantic models for the YAML schema
# ---------------------------------------------------------------------------

class RequiredDocument(BaseModel):
    document_type: str
    display_name: str = ""
    description: str = ""


class RequiredDocuments(BaseModel):
    critical: list[RequiredDocument] = Field(default_factory=list)
    important: list[RequiredDocument] = Field(default_factory=list)
    recommended: list[RequiredDocument] = Field(default_factory=list)


class ValidationRule(BaseModel):
    id: str
    description: str
    severity: IssueSeverity
    category: RuleCategory
    recommendation_template: str = ""


class ScoringWeights(BaseModel):
    completeness_weight: float = 0.35
    accuracy_weight: float = 0.25
    consistency_weight: float = 0.25
    validity_weight: float = 0.15


class DecisionThresholds(BaseModel):
    pass_threshold: float = 0.80
    needs_correction_threshold: float = 0.50
    reject_threshold: float = 0.30
    critical_rule_override: bool = True


class CategoryConfig(BaseModel):
    """Fully-typed representation of a category YAML file."""

    category_id: str
    display_name: str = ""
    version: str = "1.0"
    required_documents: RequiredDocuments = Field(default_factory=RequiredDocuments)
    metadata_schema: dict[str, Any] = Field(default_factory=dict)
    rules: list[ValidationRule] = Field(default_factory=list)
    scoring: ScoringWeights = Field(default_factory=ScoringWeights)
    decision_thresholds: DecisionThresholds = Field(default_factory=DecisionThresholds)

    # Convenience helpers -------------------------------------------------------

    @property
    def critical_doc_types(self) -> list[str]:
        return [d.document_type for d in self.required_documents.critical]

    @property
    def important_doc_types(self) -> list[str]:
        return [d.document_type for d in self.required_documents.important]

    @property
    def recommended_doc_types(self) -> list[str]:
        return [d.document_type for d in self.required_documents.recommended]

    def rules_by_category(self, category: RuleCategory) -> list[ValidationRule]:
        return [r for r in self.rules if r.category == category]


# ---------------------------------------------------------------------------
# Category registry (auto-discovers YAML files)
# ---------------------------------------------------------------------------

class CategoryService:
    """Loads and caches category configs from YAML files."""

    def __init__(self, categories_dir: Path | None = None) -> None:
        self._dir = categories_dir or settings.categories_dir
        self._cache: dict[str, CategoryConfig] = {}
        self._discover()

    # -- Public API ----------------------------------------------------------

    def get(self, category_id: str) -> CategoryConfig:
        """Return config for *category_id*, raising KeyError if not found."""
        if category_id not in self._cache:
            raise KeyError(
                f"Unknown category '{category_id}'. "
                f"Available: {list(self._cache.keys())}"
            )
        return self._cache[category_id]

    def list_categories(self) -> list[dict[str, Any]]:
        """Return summary info for every loaded category."""
        return [
            {
                "category_id": c.category_id,
                "display_name": c.display_name,
                "version": c.version,
                "rules_count": len(c.rules),
            }
            for c in self._cache.values()
        ]

    def reload(self) -> None:
        """Re-discover and reload all YAML configs (e.g. after adding a new one)."""
        self._cache.clear()
        self._discover()

    # -- Internals -----------------------------------------------------------

    def _discover(self) -> None:
        """Walk the categories directory and load every .yaml / .yml file."""
        if not self._dir.is_dir():
            return
        for path in sorted(self._dir.glob("*.yaml")):
            if path.name.startswith("_"):
                continue  # skip _template.yaml etc.
            self._load(path)
        for path in sorted(self._dir.glob("*.yml")):
            if path.name.startswith("_"):
                continue
            self._load(path)

    def _load(self, path: Path) -> None:
        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)
        if not raw or "category_id" not in raw:
            return
        cfg = CategoryConfig(**raw)
        self._cache[cfg.category_id] = cfg


# Singleton
category_service = CategoryService()
