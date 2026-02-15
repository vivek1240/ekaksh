"""VLM-based parser adapter via LiteLLM.

This adapter is intentionally resilient:
- Uses LiteLLM when API credentials/models are available.
- Falls back to lightweight heuristic extraction if API calls fail.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from typing import Optional, Any

import litellm
from litellm import completion_cost

# Avoid LiteLLM printing "Provider List: https://docs.litellm.ai/docs/providers"
# when the model string from a response is not recognized (e.g. missing provider prefix).
litellm.suppress_debug_info = True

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

VLM_PAGE_CLASSIFY_PROMPT = """What type of Indian document is shown in this image?
Reply with ONLY one document type 
from this list: aadhaar_card, pan_card, sale_deed, property_card_7_12, 
encumbrance_certificate, gift_deed, partition_deed, mortgage_deed, 
property_tax_receipt, mutation_entry, khata_certificate, noc_society,
 noc_bank, power_of_attorney, affidavit, utility_bill, photograph, unknown."""


def _get_response_cost_usd(response: Any, model: Optional[str] = None) -> float:
    """Get cost in USD from a LiteLLM completion response. Returns 0.0 if unavailable.
    Pass model (e.g. groq/meta-llama/...) so LiteLLM can resolve the provider and avoid
    printing 'Provider List: https://docs.litellm.ai/docs/providers' when the response
    only contains the API's raw model name."""
    try:
        cost = completion_cost(completion_response=response, model=model)
        return float(cost) if cost is not None else 0.0
    except Exception:
        return 0.0


def _normalize_classify_response(text: str) -> str:
    """Extract a single document_type from VLM classification response."""
    if not text or not isinstance(text, str):
        return "unknown"
    text = text.strip().lower()
    # Take first line or first word that looks like a type (snake_case)
    match = re.search(r"[a-z][a-z0-9_]+", text)
    if match:
        return match.group(0).strip()
    return "unknown"


def _group_pages_into_segments(
    page_images: list[bytes],
    page_types: list[str],
) -> list[dict[str, Any]]:
    """Group consecutive pages with the same document_type into segments."""
    if not page_images or not page_types:
        return []
    # Align lengths
    n = min(len(page_images), len(page_types))
    page_images = page_images[:n]
    page_types = [page_types[i].strip().lower() or "unknown" for i in range(n)]

    segments: list[dict[str, Any]] = []
    i = 0
    while i < n:
        doc_type = page_types[i]
        start = i
        while i < n and page_types[i] == doc_type:
            i += 1
        segments.append({
            "type": doc_type,
            "pages": page_images[start:i],
            "page_range": (start, i - 1),
        })
    return segments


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
                cost_usd=_get_response_cost_usd(response, model=self.model),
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
                observations=[f"VLM parse fallback used due to error: {type(exc).__name__}: {exc!s}"],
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

    def _pdf_all_pages_to_png(self, content: bytes) -> list[bytes]:
        """Render every page of the PDF to PNG. Returns one byte array per page."""
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=content, filetype="pdf")
            try:
                out: list[bytes] = []
                for i in range(len(doc)):
                    page = doc[i]
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    out.append(pix.tobytes("png"))
                return out
            finally:
                doc.close()
        except Exception:
            return []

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
        cost_usd: float = 0.0,
    ) -> ParsedDocument:
        parsed_usage = ParseUsage(
            input_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
            output_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
            cost_usd=cost_usd,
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
            observations=self._normalize_observations(payload.get("observations")),
            usage=parsed_usage,
        )

    def _normalize_observations(self, value: Any) -> list[str]:
        """Ensure observations is a list of strings. LLM may return a single string."""
        if value is None:
            return []
        if isinstance(value, str):
            return [value.strip()] if value.strip() else []
        if isinstance(value, list):
            return [str(x).strip() for x in value if str(x).strip()]
        return []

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

    async def _classify_single_page(self, page_png: bytes) -> str:
        """Classify one page image; returns document_type string."""
        data_url = f"data:image/png;base64,{base64.b64encode(page_png).decode('ascii')}"
        model = self.fallback_model or self.model
        try:
            completion_kwargs: dict[str, Any] = {
                "model": model,
                "temperature": 0.0,
                "max_tokens": 64,
                "messages": [
                    {"role": "system", "content": VLM_PAGE_CLASSIFY_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Document type (one word from the list):"},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    },
                ],
            }
            api_key = self._resolve_api_key(model)
            if api_key:
                completion_kwargs["api_key"] = api_key
            response = await litellm.acompletion(**completion_kwargs)
            raw = (response.choices[0].message.content or "").strip()
            return _normalize_classify_response(raw)
        except Exception:
            return "unknown"

    async def classify_pages(self, pages: list[bytes]) -> list[str]:
        """Lightweight classification of each page; returns list of document_type strings."""
        if not pages:
            return []
        tasks = [self._classify_single_page(p) for p in pages]
        return list(await asyncio.gather(*tasks))

    async def _extract_segment(
        self,
        document_id: str,
        filename: str,
        segment: dict[str, Any],
        hints: Optional[dict] = None,
    ) -> ParsedDocument:
        """Full VLM extraction for one segment (multi-page same doc type)."""
        start = time.perf_counter()
        hints = hints or {}
        page_images: list[bytes] = segment["pages"]
        page_range: tuple[int, int] = segment["page_range"]
        doc_type_hint = segment.get("type") or hints.get("expected_type")

        content_parts: list[dict[str, Any]] = [
            {"type": "text", "text": self._build_hint_text(filename, hints) + f" Document type hint: {doc_type_hint or 'any'}."},
        ]
        for png_bytes in page_images:
            data_url = f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}"
            content_parts.append({"type": "image_url", "image_url": {"url": data_url}})

        try:
            completion_kwargs: dict[str, Any] = {
                "model": self.model,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": VLM_PARSE_PROMPT},
                    {"role": "user", "content": content_parts},
                ],
            }
            api_key = self._resolve_api_key(self.model)
            if api_key:
                completion_kwargs["api_key"] = api_key

            response = await litellm.acompletion(**completion_kwargs)
            payload = self._parse_response_json(response.choices[0].message.content)
            latency_ms = int((time.perf_counter() - start) * 1000)
            parsed = self._to_parsed_document(
                document_id=document_id,
                filename=filename,
                payload=payload,
                latency_ms=latency_ms,
                usage=getattr(response, "usage", None),
                cost_usd=_get_response_cost_usd(response, model=self.model),
            )
            parsed.source_page_range = page_range
            parsed.is_multi_doc_source = True
            if payload.get("document_type"):
                parsed.document_type = _normalize_classify_response(str(payload["document_type"]))
            elif doc_type_hint:
                parsed.document_type = doc_type_hint
            parsed.page_count = len(page_images)
            return parsed
        except Exception as exc:
            text_guess = ""
            guessed_type, confidence = DocumentType.UNKNOWN, 0.0
            if doc_type_hint:
                confidence = 0.6
            return ParsedDocument(
                document_id=document_id,
                source_filename=filename,
                parser_used=self.parser_name,
                document_type=doc_type_hint or (guessed_type.value if guessed_type != DocumentType.UNKNOWN else None),
                document_type_confidence=max(0.4, confidence),
                extracted_text=text_guess,
                structured_fields={},
                extraction_quality=ExtractionQuality.LOW,
                observations=[f"Segment extract failed: {type(exc).__name__}: {exc!s}"],
                usage=ParseUsage(
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    model_used=self.model,
                    api_calls_made=0,
                ),
                source_page_range=page_range,
                segment_index=None,
                is_multi_doc_source=True,
                page_count=len(page_images),
            )

    async def parse_multi(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> list[ParsedDocument]:
        """Parse a file that may contain multiple documents. Returns one ParsedDocument per segment."""
        hints = hints or {}
        if content_type != "application/pdf":
            single = await self.parse(document_id, filename, content, content_type, hints)
            return [single]

        pages = self._pdf_all_pages_to_png(content)
        if len(pages) <= 1:
            single = await self.parse(document_id, filename, content, content_type, hints)
            return [single]

        page_types = await self.classify_pages(pages)
        segments = _group_pages_into_segments(pages, page_types)
        results: list[ParsedDocument] = []
        for i, seg in enumerate(segments):
            sub_id = f"{document_id}_seg{i}"
            parsed = await self._extract_segment(sub_id, filename, seg, hints)
            parsed.segment_index = i
            results.append(parsed)
        return results

