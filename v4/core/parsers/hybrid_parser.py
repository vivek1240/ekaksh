"""Hybrid parser adapter that escalates from cheap parser to expensive parser."""

from __future__ import annotations

from typing import Optional

from v4.core.parsers.base import DocumentParser, ParsedDocument


class HybridParser:
    """Try cheap parser first, escalate to expensive parser if quality is low."""

    def __init__(
        self,
        cheap_parser: DocumentParser,
        expensive_parser: DocumentParser,
        quality_threshold: str = "medium",
    ) -> None:
        self.cheap = cheap_parser
        self.expensive = expensive_parser
        self.quality_threshold = quality_threshold

    @property
    def parser_name(self) -> str:
        return "hybrid"

    def supported_formats(self) -> list[str]:
        # intersection is strict; union is practical for routing support checks
        return sorted(set(self.cheap.supported_formats()) | set(self.expensive.supported_formats()))

    async def parse(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> ParsedDocument:
        result = await self.cheap.parse(
            document_id=document_id,
            filename=filename,
            content=content,
            content_type=content_type,
            hints=hints,
        )
        if self._needs_escalation(result):
            high = await self.expensive.parse(
                document_id=document_id,
                filename=filename,
                content=content,
                content_type=content_type,
                hints=hints,
            )
            high.observations.append(
                f"Escalated from {self.cheap.parser_name} to {self.expensive.parser_name}"
            )
            return high
        return result

    def _needs_escalation(self, result: ParsedDocument) -> bool:
        if result.extraction_quality.value == "low":
            return True
        if len(result.extracted_text.strip()) < 50:
            return True
        return self.quality_threshold == "high" and result.extraction_quality.value != "high"

    async def parse_multi(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str,
        hints: Optional[dict] = None,
    ) -> list[ParsedDocument]:
        # Hybrid: use cheap parser's parse_multi if it exists and is non-trivial; else single parse then escalate
        cheap_results = await self.cheap.parse_multi(
            document_id, filename, content, content_type, hints
        )
        if len(cheap_results) == 1 and not self._needs_escalation(cheap_results[0]):
            return cheap_results
        # Otherwise escalate entire file through expensive parser (which may do its own segmentation)
        expensive_results = await self.expensive.parse_multi(
            document_id, filename, content, content_type, hints
        )
        for r in expensive_results:
            r.observations.append(
                f"Escalated from {self.cheap.parser_name} to {self.expensive.parser_name}"
            )
        return expensive_results

