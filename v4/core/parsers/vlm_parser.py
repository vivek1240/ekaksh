"""VLM-based parser adapter via LiteLLM.

This adapter is intentionally resilient:
- Uses LiteLLM when API credentials/models are available.
- Falls back to lightweight heuristic extraction if API calls fail.
"""

from __future__ import annotations

import base64
import json
import time
from typing import Optional, Any

import litellm

from v4.config.settings import settings
from v4.core.parsers.base import DocumentParser, ParsedDocument, ParseUsage, ExtractionQuality
from v4.utils.text_utils import reclassify_by_patterns
from v4.models.enums import DocumentType


VLM_PARSE_PROMPT = """You are a document analysis expert for Indian government documents.
Analyze the provided document image(s) and extract all text and structured information.

Respond ONLY as JSON object with keys:
- document_type
- document_type_confidence
- language_detected
- extraction_quality
- extracted_text
- structured_fields
- observations
"""


class VLMParser:
    """Parses documents using Vision LLMs through LiteLLM."""

    def __init__(
        self,
        model: str,
        fallback_model: Optional[str] = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> None:
        self.model = model
        self.fallback_model = fallback_model
        self.temperature = temperature
        self.max_tokens = max_tokens

    @property
    def parser_name(self) -> str:
        return "vlm"

    def supported_formats(self) -> list[str]:
        return [
            "application/pdf",
            "image/jpeg",
            "image/png",
            "image/tiff",
            "image/bmp",
            "image/gif",
            "image/webp",
        ]

    async def parse(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> ParsedDocument:
        start = time.perf_counter()
        hints = hints or {}

        data_url = self._to_data_url(content, content_type)

        try:
            completion_kwargs: dict[str, Any] = {
                "model": self.model,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": VLM_PARSE_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": self._build_hint_text(filename, hints)},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    },
                ],
            }
            api_key = self._resolve_api_key(self.model)
            if api_key:
                completion_kwargs["api_key"] = api_key

            response = await litellm.acompletion(
                **completion_kwargs,
            )
            payload = self._parse_response_json(response.choices[0].message.content)
            return self._to_parsed_document(
                document_id=document_id,
                filename=filename,
                payload=payload,
                latency_ms=int((time.perf_counter() - start) * 1000),
                usage=getattr(response, "usage", None),
            )
        except Exception as exc:
            # Safe fallback path to keep pipeline running during API/rate issues.
            text_guess = self._fallback_text_guess(content)
            guessed_type, confidence = reclassify_by_patterns(
                text_guess,
                DocumentType.UNKNOWN,
            )
            return ParsedDocument(
                document_id=document_id,
                source_filename=filename,
                parser_used=self.parser_name,
                document_type=(
                    hints.get("expected_type")
                    or (guessed_type.value if guessed_type != DocumentType.UNKNOWN else None)
                ),
                document_type_confidence=max(0.4, confidence),
                extracted_text=text_guess,
                structured_fields={},
                extraction_quality=ExtractionQuality.LOW,
                observations=[f"VLM parse fallback used due to error: {type(exc).__name__}"],
                usage=ParseUsage(
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    model_used=self.model,
                    api_calls_made=0,
                ),
            )

    def _build_hint_text(self, filename: str, hints: dict[str, Any]) -> str:
        expected = hints.get("expected_type")
        if expected:
            return f"Filename: {filename}. Expected type hint: {expected}."
        return f"Filename: {filename}."

    def _resolve_api_key(self, model_name: str) -> Optional[str]:
        provider = (model_name.split("/", 1)[0].lower() if "/" in model_name else "").strip()
        if provider == "openai":
            return settings.openai_api_key or None
        if provider == "groq":
            return settings.groq_api_key or None
        return None

    def _to_data_url(self, content: bytes, content_type: str) -> str:
        safe_type = (content_type or "application/octet-stream").lower()
        # Most vision chat APIs expect image inputs for image_url content.
        # For PDFs we render page-1 to PNG so requests are accepted.
        if safe_type == "application/pdf":
            png_bytes = self._pdf_first_page_to_png(content)
            encoded = base64.b64encode(png_bytes).decode("ascii")
            return f"data:image/png;base64,{encoded}"
        encoded = base64.b64encode(content).decode("ascii")
        return f"data:{safe_type};base64,{encoded}"

    def _pdf_first_page_to_png(self, content: bytes) -> bytes:
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=content, filetype="pdf")
            try:
                if len(doc) == 0:
                    return b""
                page = doc[0]
                # 2x zoom gives a clearer raster for OCR-like VLM extraction.
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                return pix.tobytes("png")
            finally:
                doc.close()
        except Exception:
            # Keep fallback path alive; downstream logic handles errors.
            return content

    def _parse_response_json(self, content: Any) -> dict[str, Any]:
        if isinstance(content, dict):
            return content
        if not content:
            return {}
        if isinstance(content, str):
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                return {"extracted_text": content}
        return {}

    def _to_parsed_document(
        self,
        document_id: str,
        filename: str,
        payload: dict[str, Any],
        latency_ms: int,
        usage: Any,
    ) -> ParsedDocument:
        parsed_usage = ParseUsage(
            input_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
            output_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
            latency_ms=latency_ms,
            model_used=self.model,
            api_calls_made=1,
        )
        return ParsedDocument(
            document_id=document_id,
            source_filename=filename,
            parser_used=self.parser_name,
            document_type=payload.get("document_type"),
            document_type_confidence=self._normalize_confidence(
                payload.get("document_type_confidence", 0.0)
            ),
            extracted_text=str(payload.get("extracted_text", "") or ""),
            structured_fields=payload.get("structured_fields", {}) or {},
            language_detected=payload.get("language_detected"),
            page_count=int(payload.get("page_count", 1) or 1),
            extraction_quality=ExtractionQuality(
                str(payload.get("extraction_quality", "medium")).lower()
            )
            if str(payload.get("extraction_quality", "medium")).lower() in {"high", "medium", "low"}
            else ExtractionQuality.MEDIUM,
            observations=list(payload.get("observations", []) or []),
            usage=parsed_usage,
        )

    def _normalize_confidence(self, value: Any) -> float:
        if isinstance(value, (int, float)):
            raw = float(value)
        elif isinstance(value, str):
            txt = value.strip().lower()
            named = {"high": 0.9, "medium": 0.6, "low": 0.3}
            if txt in named:
                return named[txt]
            if txt.endswith("%"):
                txt = txt[:-1].strip()
            try:
                raw = float(txt)
            except ValueError:
                return 0.0
        else:
            return 0.0

        if raw > 1.0 and raw <= 100.0:
            raw = raw / 100.0
        return max(0.0, min(1.0, raw))

    def _fallback_text_guess(self, content: bytes) -> str:
        # Best-effort decode for text-like payloads.
        for enc in ("utf-8", "latin-1"):
            try:
                txt = content.decode(enc, errors="ignore").strip()
                if txt:
                    return txt[:8000]
            except Exception:
                continue
        return ""

