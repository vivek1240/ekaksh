"""Usage and cost tracking models."""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Literal

from pydantic import BaseModel


class UsageRecord(BaseModel):
    record_id: str
    application_id: str
    batch_id: Optional[str] = None
    timestamp: datetime

    call_type: Literal["parse", "llm_validate", "llm_recommend", "llm_classification", "llm_evaluation"]
    model_used: str
    parser_type: Optional[str] = None
    provider: str

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0

    input_cost: float = 0.0
    output_cost: float = 0.0
    total_cost: float = 0.0

    latency_ms: int = 0
    success: bool = True
    error_message: Optional[str] = None


class ApplicationUsageSummary(BaseModel):
    application_id: str
    parser_type: str = "unknown"
    total_parse_calls: int = 0
    total_llm_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    total_latency_ms: int = 0
    parser_model: str = ""
    llm_model: str = ""

