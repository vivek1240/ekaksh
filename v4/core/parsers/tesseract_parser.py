"""Local OCR adapter using pytesseract."""

from __future__ import annotations

import time
from typing import Optional

from v4.core.parsers.base import DocumentParser, ParsedDocument, ParseUsage, ExtractionQuality


class TesseractParser:
    """Parses documents with local Tesseract OCR (best-effort adapter)."""

    def __init__(self, languages: str = "eng+hin") -> None:
        self.languages = languages

    @property
    def parser_name(self) -> str:
        return "tesseract"

    def supported_formats(self) -> list[str]:
        return ["application/pdf", "image/jpeg", "image/png", "image/tiff", "image/bmp"]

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
            import io
            from PIL import Image
            import pytesseract

            image = Image.open(io.BytesIO(content))
            text = pytesseract.image_to_string(image, lang=self.languages)
        except Exception as exc:
            observations.append(f"Tesseract OCR failed: {type(exc).__name__}")

        return ParsedDocument(
            document_id=document_id,
            source_filename=filename,
            parser_used=self.parser_name,
            document_type=(hints or {}).get("expected_type"),
            document_type_confidence=0.5 if (hints or {}).get("expected_type") else 0.0,
            extracted_text=text,
            structured_fields={},
            extraction_quality=ExtractionQuality.LOW if not text else ExtractionQuality.MEDIUM,
            observations=observations,
            usage=ParseUsage(
                latency_ms=int((time.perf_counter() - start) * 1000),
                model_used=f"tesseract-{self.languages}",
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

