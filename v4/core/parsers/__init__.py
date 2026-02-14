"""Ekaksh V4 pluggable parsing layer — parser factory and adapters.

Usage:
    from v4.core.parsers import create_parser
    parser = create_parser(parser_config)
    result = await parser.parse(document_id, filename, content, content_type)
"""

from v4.core.parsers.base import DocumentParser, ParsedDocument, ParseUsage
from v4.config.parser_config import ParserConfig


def create_parser(config: ParserConfig) -> DocumentParser:
    """Factory that returns the configured parser adapter.

    Selection is driven entirely by config — no code changes
    needed to switch parsers.
    """
    match config.parser_type:
        case "vlm":
            from v4.core.parsers.vlm_parser import VLMParser

            return VLMParser(
                model=config.vlm_model,
                fallback_model=config.vlm_fallback_model,
                temperature=config.vlm_temperature,
                max_tokens=config.vlm_max_tokens,
            )
        case "llamaparse":
            from v4.core.parsers.llamaparse_parser import LlamaParseParser

            return LlamaParseParser(
                api_key=config.llama_cloud_api_key,
                premium_mode=config.llamaparse_premium,
            )
        case "tesseract":
            from v4.core.parsers.tesseract_parser import TesseractParser

            return TesseractParser(languages=config.tesseract_languages)
        case "docling":
            from v4.core.parsers.docling_parser import DoclingParser

            return DoclingParser()
        case "hybrid":
            from v4.core.parsers.hybrid_parser import HybridParser

            cheap_cfg = config.model_copy(update={"parser_type": config.hybrid_cheap_parser})
            expensive_cfg = config.model_copy(update={"parser_type": config.hybrid_expensive_parser})
            cheap = create_parser(cheap_cfg)
            expensive = create_parser(expensive_cfg)
            return HybridParser(cheap, expensive, config.hybrid_quality_threshold)
        case _:
            raise ValueError(f"Unknown parser type: {config.parser_type}")


__all__ = ["create_parser", "DocumentParser", "ParsedDocument", "ParseUsage"]
