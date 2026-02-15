"""Parser interfaces and shared models for Ekaksh V4."""

from __future__ import annotations

from enum import Enum
from typing import Optional, Protocol, runtime_checkable, Any

from pydantic import BaseModel, Field


class ExtractionQuality(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ParseUsage(BaseModel):
    """Usage tracking for parser calls (API-based and local)."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    model_used: Optional[str] = None
    api_calls_made: int = 0


class ParsedDocument(BaseModel):
    """Universal parser output contract consumed by the pipeline."""

    document_id: str
    source_filename: str
    parser_used: str

    document_type: Optional[str] = None
    document_type_confidence: float = 0.0

    extracted_text: str
    structured_fields: dict[str, Any] = Field(default_factory=dict)
    language_detected: Optional[str] = None
    page_count: int = 1

    extraction_quality: ExtractionQuality = ExtractionQuality.MEDIUM
    observations: list[str] = Field(default_factory=list)

    usage: ParseUsage = Field(default_factory=ParseUsage)

    # Segmentation provenance (when split from a multi-document PDF)
    source_page_range: Optional[tuple[int, int]] = None
    segment_index: Optional[int] = None
    is_multi_doc_source: bool = False


@runtime_checkable
class DocumentParser(Protocol):
    """Protocol all parser adapters must implement."""

    async def parse(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> ParsedDocument:
        ...

    async def parse_multi(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> list[ParsedDocument]:
        """Parse a file that may contain multiple documents. Returns one ParsedDocument per document (or segment)."""
        ...

    def supported_formats(self) -> list[str]:
        ...

    @property
    def parser_name(self) -> str:
        ...

