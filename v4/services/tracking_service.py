"""In-memory usage tracking service."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from uuid import uuid4

from v4.models.tracking import UsageRecord, ApplicationUsageSummary


class TrackingService:
    def __init__(self) -> None:
        self._records: list[UsageRecord] = []
        self._by_app: dict[str, list[UsageRecord]] = defaultdict(list)

    def log(self, record: UsageRecord) -> None:
        self._records.append(record)
        self._by_app[record.application_id].append(record)

    def log_simple(
        self,
        *,
        application_id: str,
        call_type: str,
        model_used: str,
        provider: str,
        latency_ms: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_cost: float = 0.0,
        parser_type: str | None = None,
        success: bool = True,
        error_message: str | None = None,
    ) -> None:
        self.log(
            UsageRecord(
                record_id=str(uuid4()),
                application_id=application_id,
                timestamp=datetime.utcnow(),
                call_type=call_type,  # type: ignore[arg-type]
                model_used=model_used,
                provider=provider,
                parser_type=parser_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                total_cost=total_cost,
                latency_ms=latency_ms,
                success=success,
                error_message=error_message,
            )
        )

    def summarize(self, application_id: str) -> ApplicationUsageSummary:
        recs = self._by_app.get(application_id, [])
        if not recs:
            return ApplicationUsageSummary(application_id=application_id)
        parser_models = [r.model_used for r in recs if r.call_type == "parse"]
        llm_models = [r.model_used for r in recs if r.call_type != "parse"]
        return ApplicationUsageSummary(
            application_id=application_id,
            parser_type=next((r.parser_type for r in recs if r.parser_type), "unknown"),
            total_parse_calls=sum(1 for r in recs if r.call_type == "parse"),
            total_llm_calls=sum(1 for r in recs if r.call_type != "parse"),
            total_input_tokens=sum(r.input_tokens for r in recs),
            total_output_tokens=sum(r.output_tokens for r in recs),
            total_cost_usd=round(sum(r.total_cost for r in recs), 6),
            total_latency_ms=sum(r.latency_ms for r in recs),
            parser_model=parser_models[-1] if parser_models else "",
            llm_model=llm_models[-1] if llm_models else "",
        )


tracking_service = TrackingService()

