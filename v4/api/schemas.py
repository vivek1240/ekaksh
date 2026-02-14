"""API schemas for request/response payloads."""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class DocumentInputSchema(BaseModel):
    document_id: str
    filename: str
    content_type: str
    data: str
    expected_type: Optional[str] = None


class ApplicationRequestSchema(BaseModel):
    application_id: str
    application_type: str = "property_transfer"
    applicant_name: Optional[str] = None
    documents: list[DocumentInputSchema] = Field(default_factory=list)
    metadata: Optional[dict[str, Any]] = None


class BatchRequestSchema(BaseModel):
    applications: list[ApplicationRequestSchema]
    priority: str = "normal"
    callback_url: Optional[str] = None

