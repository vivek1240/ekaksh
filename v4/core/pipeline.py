"""Per-application pipeline orchestration."""

from __future__ import annotations

import base64
import time
from datetime import datetime
from uuid import uuid4

from v4.config.parser_config import parser_config
from v4.core.classifier import DocumentClassifier
from v4.core.recommender import Recommender
from v4.core.scorer import Scorer
from v4.core.validator import Validator, merge_evaluations
from v4.core.parsers import create_parser
from v4.models.domain import ApplicationRequest
from v4.models.verification import VerificationResult
from v4.services.category_service import category_service
from v4.services.litellm_service import litellm_service
from v4.services.llm_evaluator import LLMEvaluator
from v4.services.tracking_service import tracking_service


class ApplicationPipeline:
    def __init__(self) -> None:
        self.parser = create_parser(parser_config)
        self.classifier = DocumentClassifier()
        self.validator = Validator()
        self.scorer = Scorer()
        self.recommender = Recommender()
        self.llm_evaluator = LLMEvaluator(litellm_service, tracking_service)

    async def run(self, app: ApplicationRequest) -> VerificationResult:
        start = time.perf_counter()
        category = category_service.get(app.application_type)

        parsed_docs = []
        for doc in app.documents:
            raw = base64.b64decode(doc.data)
            hints = {"expected_type": doc.expected_type} if doc.expected_type else {}
            segments = await self.parser.parse_multi(
                document_id=doc.document_id,
                filename=doc.filename,
                content=raw,
                content_type=doc.content_type,
                hints=hints,
            )
            for parsed in segments:
                parsed = self.classifier.classify(parsed)
                parsed_docs.append(parsed)
                tracking_service.log_simple(
                    application_id=app.application_id,
                    call_type="parse",
                    parser_type=self.parser.parser_name,
                    model_used=parsed.usage.model_used or self.parser.parser_name,
                    provider=(parsed.usage.model_used or self.parser.parser_name).split("/")[0],
                    latency_ms=parsed.usage.latency_ms,
                    input_tokens=parsed.usage.input_tokens,
                    output_tokens=parsed.usage.output_tokens,
                    total_cost=parsed.usage.cost_usd,
                )

        if parser_config.llm_classification_enabled:
            expected_types = (
                category.critical_doc_types
                + category.important_doc_types
                + category.recommended_doc_types
            )
            for parsed in parsed_docs:
                doc_type, confidence, _ = await self.llm_evaluator.classify_document(
                    app.application_id,
                    parsed.extracted_text or "",
                    expected_types=expected_types or None,
                )
                parsed.document_type = doc_type
                parsed.document_type_confidence = max(parsed.document_type_confidence, confidence)

        docs_detected = [d.document_type for d in parsed_docs if d.document_type]
        critical_missing = [d for d in category.critical_doc_types if d not in docs_detected]
        important_missing = [d for d in category.important_doc_types if d not in docs_detected]
        recommended_missing = [d for d in category.recommended_doc_types if d not in docs_detected]

        metadata_extracted = self._aggregate_metadata(parsed_docs)
        rule_evals = self.validator.evaluate_rules(
            category=category,
            docs=[d.model_dump() for d in parsed_docs],
            metadata=metadata_extracted,
        )
        if parser_config.llm_evaluation_enabled:
            extracted_texts: dict[str, str] = {}
            for d in parsed_docs:
                key = d.document_id
                existing = extracted_texts.get(key, "")
                extracted_texts[key] = (existing + "\n\n" + (d.extracted_text or "")).strip() if existing else (d.extracted_text or "")
            llm_evals = await self.llm_evaluator.evaluate_rules(
                app.application_id,
                extracted_texts,
                category.rules,
                metadata_extracted,
            )
            final_evals = merge_evaluations(rule_evals, llm_evals)
        else:
            final_evals = rule_evals
        scores = self.scorer.compute_scores(category, final_evals)
        decision = self.validator.decide(scores["overall_score"], final_evals, category)  # type: ignore[arg-type]
        recs, rec_summary = self.recommender.generate(final_evals)

        return VerificationResult(
            application_id=app.application_id,
            verification_id=f"EKA-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{str(uuid4())[:8]}",
            timestamp=datetime.utcnow(),
            processing_time_ms=int((time.perf_counter() - start) * 1000),
            application_type=app.application_type,
            decision=decision,
            decision_reasoning="Decision based on weighted scores and critical rule override.",
            completeness=scores["completeness"],  # type: ignore[arg-type]
            accuracy=scores["accuracy"],  # type: ignore[arg-type]
            consistency=scores["consistency"],  # type: ignore[arg-type]
            validity=scores["validity"],  # type: ignore[arg-type]
            confidence=scores["confidence"],  # type: ignore[arg-type]
            overall_score=scores["overall_score"],  # type: ignore[arg-type]
            overall_reasoning=scores["overall_reasoning"],  # type: ignore[arg-type]
            metadata_extracted=metadata_extracted,
            documents_detected=docs_detected,
            documents_missing_critical=critical_missing,
            documents_missing_important=important_missing,
            documents_missing_recommended=recommended_missing,
            recommendations=recs,
            recommendation_summary=rec_summary,
            usage=tracking_service.summarize(app.application_id),
        )

    def _aggregate_metadata(self, parsed_docs: list) -> dict:
        # Lightweight metadata merge for Phase 1.
        out = {"buyer": {}, "seller": {}, "property": {}, "transaction": {}}
        for d in parsed_docs:
            fields = d.structured_fields or {}
            for top in out:
                if isinstance(fields.get(top), dict):
                    out[top].update(fields[top])
            # direct aliases from generic extraction
            if "name" in fields and not out["buyer"].get("name"):
                out["buyer"]["name"] = fields["name"]
            if "buyer_name" in fields:
                out["buyer"]["name"] = fields["buyer_name"]
            if "seller_name" in fields:
                out["seller"]["name"] = fields["seller_name"]
            if "survey_number" in fields:
                out["property"]["survey_number"] = fields["survey_number"]
        return out

