"""Docling adapter (local OSS parser)."""

from __future__ import annotations

import time
from typing import Optional

from v4.core.parsers.base import ParsedDocument, ParseUsage, ExtractionQuality


class DoclingParser:
    @property
    def parser_name(self) -> str:
        return "docling"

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
        try:
            # Placeholder integration (docling APIs vary by version).
            # Kept soft-failing to keep parser contract stable.
            from docling.document_converter import DocumentConverter  # type: ignore
            import tempfile
            from pathlib import Path

            suffix = ".pdf" if content_type == "application/pdf" else ".png"
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / f"doc{suffix}"
                p.write_bytes(content)
                converter = DocumentConverter()
                result = converter.convert(str(p))
                text = result.document.export_to_markdown()
        except Exception as exc:
            observations.append(f"Docling parse failed: {type(exc).__name__}")

        return ParsedDocument(
            document_id=document_id,
            source_filename=filename,
            parser_used=self.parser_name,
            document_type=(hints or {}).get("expected_type"),
            document_type_confidence=0.5 if (hints or {}).get("expected_type") else 0.0,
            extracted_text=text,
            structured_fields={},
            extraction_quality=ExtractionQuality.MEDIUM if text else ExtractionQuality.LOW,
            observations=observations,
            usage=ParseUsage(
                latency_ms=int((time.perf_counter() - start) * 1000),
                model_used="docling",
                api_calls_made=0,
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

