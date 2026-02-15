"""LLM-based document classification and rule evaluation for Ekaksh V4.

Sends extracted text + defined rules as prompts to a text-only LLM for
classification and verification, with cost tracking via TrackingService.
"""

from __future__ import annotations

import time
from typing import Any, Optional

import litellm
from litellm import completion_cost

from v4.config.parser_config import parser_config
from v4.models.enums import DocumentType, RuleCategory, RuleStatus
from v4.models.verification import RuleEvaluation
from v4.services.category_service import ValidationRule
from v4.services.litellm_service import LiteLLMService
from v4.services.tracking_service import TrackingService


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

CLASSIFICATION_SYSTEM = """You are a document classification expert for Indian property and identity documents.
Given the extracted text from a document, classify it into exactly one of the allowed types.
Respond only with valid JSON. Use lowercase snake_case for document_type."""

CLASSIFICATION_USER_TEMPLATE = """Classify this document based on the extracted text below.

Allowed document types (choose exactly one):
{allowed_types}

Extracted text:
---
{extracted_text}
---

If the text is empty or unreadable, respond with document_type "unknown".
Respond in JSON with keys: document_type, confidence (0.0-1.0), reasoning (brief)."""


VERIFICATION_SYSTEM = """You are a document verification expert for Indian property transfer applications.
Evaluate each rule against the provided documents and metadata. For each rule, determine if it PASSES, FAILS, or PARTIAL_FAIL.
Use CANNOT_VERIFY only when the documents do not contain enough information to evaluate the rule.
Respond only with valid JSON: a single object with key "evaluations" containing an array of objects with keys: rule_id, status, reasoning, confidence (0.0-1.0)."""

VERIFICATION_USER_TEMPLATE = """Evaluate the following rules against the provided documents and metadata.

Documents (document_type and extracted text):
{documents_block}

Aggregated metadata (buyer, seller, property, transaction):
{metadata_block}

Rules to evaluate:
{rules_block}

Valid statuses: PASS, FAIL, PARTIAL_FAIL, CANNOT_VERIFY.
Respond with a single JSON object: {{ "evaluations": [ {{ "rule_id": "...", "status": "...", "reasoning": "...", "confidence": 0.95 }}, ... ] }}."""


def _get_response_usage(response: Any, model: Optional[str] = None) -> tuple[int, int, float]:
    """Extract input_tokens, output_tokens, cost_usd from LiteLLM response."""
    in_tok = out_tok = 0
    if getattr(response, "usage", None):
        u = response.usage
        in_tok = getattr(u, "prompt_tokens", 0) or getattr(u, "input_tokens", 0)
        out_tok = getattr(u, "completion_tokens", 0) or getattr(u, "output_tokens", 0)
    cost = 0.0
    try:
        cost = completion_cost(completion_response=response, model=model or getattr(response, "model", None))
        cost = float(cost) if cost is not None else 0.0
    except Exception:
        pass
    return in_tok, out_tok, cost


def _provider_from_model(model: str) -> str:
    """Derive provider string for tracking (e.g. openai/gpt-4o-mini -> openai)."""
    if "/" in model:
        return model.split("/")[0]
    return model or "unknown"


def _normalize_rule_status(s: str) -> RuleStatus:
    """Map LLM status string to RuleStatus enum."""
    u = (s or "").strip().upper().replace("-", "_")
    if u == "PASS":
        return RuleStatus.PASS
    if u in ("FAIL", "FAILED"):
        return RuleStatus.FAIL
    if u in ("PARTIAL_FAIL", "PARTIAL"):
        return RuleStatus.PARTIAL_FAIL
    if u == "CANNOT_VERIFY":
        return RuleStatus.CANNOT_VERIFY
    return RuleStatus.CANNOT_VERIFY


class LLMEvaluator:
    """Post-parse LLM service for classification and rule evaluation."""

    def __init__(
        self,
        litellm_service: LiteLLMService,
        tracking_service: TrackingService,
    ) -> None:
        self.llm = litellm_service
        self.tracker = tracking_service

    def _classification_allowed_types(self, expected_types: Optional[list[str]] = None) -> str:
        if expected_types:
            return ", ".join(sorted(expected_types))
        return ", ".join(d.value for d in DocumentType)

    async def classify_document(
        self,
        application_id: str,
        extracted_text: str,
        expected_types: Optional[list[str]] = None,
    ) -> tuple[str, float, str]:
        """LLM-based document classification. Returns (document_type, confidence, reasoning)."""
        model = parser_config.evaluation_model
        fallback = parser_config.evaluation_fallback_model
        allowed = self._classification_allowed_types(expected_types)
        user_content = CLASSIFICATION_USER_TEMPLATE.format(
            allowed_types=allowed,
            extracted_text=(extracted_text or "").strip() or "(no text extracted)",
        )
        messages = [
            {"role": "system", "content": CLASSIFICATION_SYSTEM},
            {"role": "user", "content": user_content},
        ]
        start = time.perf_counter()
        try:
            data, resp = await self.llm.ajson_completion(
                model=model,
                messages=messages,
                temperature=parser_config.evaluation_temperature,
                max_tokens=parser_config.evaluation_max_tokens,
                fallback_model=fallback,
            )
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            self.tracker.log_simple(
                application_id=application_id,
                call_type="llm_classification",
                model_used=model,
                provider=_provider_from_model(model),
                latency_ms=elapsed_ms,
                success=False,
                error_message=str(e),
            )
            raise
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        in_tok, out_tok, cost = _get_response_usage(resp, model)
        self.tracker.log_simple(
            application_id=application_id,
            call_type="llm_classification",
            model_used=model,
            provider=_provider_from_model(model),
            latency_ms=elapsed_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_cost=cost,
        )
        doc_type = (data.get("document_type") or "unknown").strip().lower().replace(" ", "_")
        confidence = float(data.get("confidence", 0.5))
        if confidence < 0 or confidence > 1:
            confidence = 0.5
        reasoning = str(data.get("reasoning", "")) or "LLM classification."
        # Normalize to allowed set
        allowed_set = {d.value for d in DocumentType}
        if expected_types:
            allowed_set = set(expected_types)
        if doc_type not in allowed_set:
            for a in allowed_set:
                if a in doc_type or doc_type in a:
                    doc_type = a
                    break
            else:
                doc_type = "unknown"
        return doc_type, confidence, reasoning

    async def evaluate_rules(
        self,
        application_id: str,
        extracted_texts: dict[str, str],
        rules: list[ValidationRule],
        metadata: dict[str, Any],
    ) -> list[RuleEvaluation]:
        """Send extracted text + rules to LLM; return list of RuleEvaluation."""
        if not rules:
            return []
        model = parser_config.evaluation_model
        fallback = parser_config.evaluation_fallback_model
        documents_block = "\n\n".join(
            f"[{doc_id}] document_type: (from parser)\nText:\n{(text or '').strip() or '(none)'}"
            for doc_id, text in extracted_texts.items()
        )
        metadata_block = str(metadata) if metadata else "{}"
        rules_block = "\n".join(
            f"- {r.id} ({r.category.value}, {r.severity.value}): {r.description}"
            for r in rules
        )
        user_content = VERIFICATION_USER_TEMPLATE.format(
            documents_block=documents_block,
            metadata_block=metadata_block,
            rules_block=rules_block,
        )
        messages = [
            {"role": "system", "content": VERIFICATION_SYSTEM},
            {"role": "user", "content": user_content},
        ]
        start = time.perf_counter()
        try:
            data, resp = await self.llm.ajson_completion(
                model=model,
                messages=messages,
                temperature=parser_config.evaluation_temperature,
                max_tokens=parser_config.evaluation_max_tokens,
                fallback_model=fallback,
            )
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            self.tracker.log_simple(
                application_id=application_id,
                call_type="llm_evaluation",
                model_used=model,
                provider=_provider_from_model(model),
                latency_ms=elapsed_ms,
                success=False,
                error_message=str(e),
            )
            raise
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        in_tok, out_tok, cost = _get_response_usage(resp, model)
        self.tracker.log_simple(
            application_id=application_id,
            call_type="llm_evaluation",
            model_used=model,
            provider=_provider_from_model(model),
            latency_ms=elapsed_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_cost=cost,
        )
        evaluations = data.get("evaluations") or data.get("rule_evaluations") or []
        if not isinstance(evaluations, list):
            evaluations = []
        rule_by_id = {r.id: r for r in rules}
        result: list[RuleEvaluation] = []
        for item in evaluations:
            rule_id = str(item.get("rule_id") or "").strip()
            if not rule_id or rule_id not in rule_by_id:
                continue
            rule = rule_by_id[rule_id]
            status = _normalize_rule_status(str(item.get("status") or ""))
            reasoning = str(item.get("reasoning") or "").strip() or "LLM evaluation."
            result.append(
                RuleEvaluation(
                    rule_id=rule.id,
                    description=rule.description,
                    category=rule.category,
                    severity=rule.severity,
                    status=status,
                    reasoning=reasoning,
                )
            )
        # Ensure every rule has an evaluation; fill missing with CANNOT_VERIFY
        for rule in rules:
            if not any(e.rule_id == rule.id for e in result):
                result.append(
                    RuleEvaluation(
                        rule_id=rule.id,
                        description=rule.description,
                        category=rule.category,
                        severity=rule.severity,
                        status=RuleStatus.CANNOT_VERIFY,
                        reasoning="LLM did not return evaluation for this rule.",
                    )
                )
        return result
