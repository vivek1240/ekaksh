"""Core domain models for Ekaksh V4."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class DocumentInput(BaseModel):
    document_id: str
    filename: str
    content_type: str
    data: str  # base64-encoded bytes
    expected_type: Optional[str] = None


class ApplicationRequest(BaseModel):
    application_id: str
    application_type: str = "property_transfer"
    applicant_name: Optional[str] = None
    documents: list[DocumentInput] = Field(default_factory=list)
    metadata: Optional[dict[str, Any]] = None


class BatchRequest(BaseModel):
    applications: list[ApplicationRequest]
    priority: str = "normal"
    callback_url: Optional[str] = None


class BatchSummary(BaseModel):
    batch_id: str
    created_at: datetime
    total_applications: int
    completed: int = 0
    failed: int = 0
    pending: int = 0
    status: str = "processing"

