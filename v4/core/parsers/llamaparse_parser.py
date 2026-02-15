"""LlamaParse adapter (V3-compatibility path)."""

from __future__ import annotations

import io
import time
from typing import Optional

from v4.core.parsers.base import DocumentParser, ParsedDocument, ParseUsage, ExtractionQuality

# LlamaParse pricing (USD per page): $3/1000 pages (accurate), $45/1000 (premium)
LLAMAPARSE_COST_PER_PAGE_STANDARD = 0.003
LLAMAPARSE_COST_PER_PAGE_PREMIUM = 0.045


def _get_page_count(content: bytes, content_type: str) -> int:
    """Infer page count from file content for cost estimation. PDF = actual pages; image = 1."""
    content_type = (content_type or "").lower()
    if content_type == "application/pdf":
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=content, filetype="pdf")
            try:
                return max(1, len(doc))
            finally:
                doc.close()
        except Exception:
            return 1
    if content_type.startswith("image/"):
        return 1
    return 1


class LlamaParseParser:
    """Parses documents using LlamaParse cloud API."""

    def __init__(self, api_key: str, premium_mode: bool = True) -> None:
        self.api_key = api_key
        self.premium_mode = premium_mode
        self._client = None
        try:
            from llama_parse import LlamaParse

            self._client = LlamaParse(
                api_key=api_key,
                premium_mode=premium_mode,
                result_type="markdown",
            )
        except Exception:
            self._client = None

    @property
    def parser_name(self) -> str:
        return "llamaparse"

    def supported_formats(self) -> list[str]:
        return ["application/pdf", "image/jpeg", "image/png"]

    async def parse(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> ParsedDocument:
        start = time.perf_counter()
        text = ""
        observations: list[str] = []
        cost_usd = 0.0
        if self._client is None:
            observations.append("llama_parse package unavailable; returned empty text")
        else:
            try:
                docs = self._client.load_data(io.BytesIO(content), extra_info={"file_name": filename})
                text = "\n\n".join(getattr(d, "text", str(d)) for d in docs)
                # Estimate cost from LlamaParse pricing (per-page)
                pages = _get_page_count(content, content_type)
                cost_per_page = LLAMAPARSE_COST_PER_PAGE_PREMIUM if self.premium_mode else LLAMAPARSE_COST_PER_PAGE_STANDARD
                cost_usd = round(pages * cost_per_page, 6)
            except Exception as exc:
                observations.append(f"LlamaParse failed: {type(exc).__name__}")

        return ParsedDocument(
            document_id=document_id,
            source_filename=filename,
            parser_used=self.parser_name,
            document_type=(hints or {}).get("expected_type"),
            document_type_confidence=0.6 if (hints or {}).get("expected_type") else 0.0,
            extracted_text=text,
            structured_fields={},
            extraction_quality=ExtractionQuality.MEDIUM if text else ExtractionQuality.LOW,
            observations=observations,
            usage=ParseUsage(
                latency_ms=int((time.perf_counter() - start) * 1000),
                model_used="llamaparse",
                api_calls_made=1 if self._client else 0,
                cost_usd=cost_usd,
            ),
        )

    async def parse_multi(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> list[ParsedDocument]:
        parsed = await self.parse(document_id, filename, content, content_type, hints)
        return [parsed]

