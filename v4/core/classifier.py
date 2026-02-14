"""Document classifier for parsed content."""

from __future__ import annotations

from v4.models.enums import DocumentType
from v4.utils.text_utils import reclassify_by_patterns
from v4.core.parsers.base import ParsedDocument


class DocumentClassifier:
    """Classifies documents using parser output + pattern fallback."""

    def classify(self, parsed: ParsedDocument) -> ParsedDocument:
        normalized = self._normalize_document_type(parsed.document_type)
        if normalized:
            parsed.document_type = normalized
            return parsed
        guess, confidence = reclassify_by_patterns(parsed.extracted_text, DocumentType.UNKNOWN)
        if guess != DocumentType.UNKNOWN:
            parsed.document_type = guess.value
            parsed.document_type_confidence = max(parsed.document_type_confidence, confidence)
        return parsed

    def _normalize_document_type(self, raw_type: str | None) -> str | None:
        if not raw_type:
            return None
        candidate = raw_type.strip().lower().replace("-", "_").replace(" ", "_")
        alias_map = {
            "pan": DocumentType.PAN_CARD.value,
            "pan_card": DocumentType.PAN_CARD.value,
            "aadhaar": DocumentType.AADHAAR_CARD.value,
            "aadhaar_card": DocumentType.AADHAAR_CARD.value,
            "aadhar_card": DocumentType.AADHAAR_CARD.value,
            "sale_deed": DocumentType.SALE_DEED.value,
            "7_12_extract": DocumentType.PROPERTY_CARD_7_12.value,
            "property_card_7_12": DocumentType.PROPERTY_CARD_7_12.value,
        }
        if candidate in alias_map:
            return alias_map[candidate]
        valid = {d.value for d in DocumentType}
        return candidate if candidate in valid else None
