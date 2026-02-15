"""Ekaksh V4 — Parser selection and adapter-specific settings.

Switch parsers by changing PARSER_PARSER_TYPE in .env.
"""

from pydantic import Field
from pydantic_settings import BaseSettings

from v4.config.settings import _PROJECT_ROOT


class ParserConfig(BaseSettings):
    """Parser selection and per-adapter settings."""

    # Which parser to use: "vlm" | "llamaparse" | "tesseract" | "docling" | "hybrid"
    parser_type: str = "vlm"

    # --- VLM-specific ---
    # vlm_model: str = "groq/meta-llama/llama-4-scout-17b-16e-instruct"
    vlm_model: str = "openai/gpt-4o"
    vlm_fallback_model: str = "groq/meta-llama/llama-4-maverick-17b-128e-instruct"
    vlm_temperature: float = 0.0
    vlm_max_tokens: int = 4096

    # --- LlamaParse-specific ---
    llama_cloud_api_key: str = Field(default="", alias="LLAMA_CLOUD_API_KEY")
    llamaparse_premium: bool = True

    # --- Tesseract-specific ---
    tesseract_languages: str = "eng+hin"

    # --- Hybrid-specific ---
    hybrid_cheap_parser: str = "tesseract"
    hybrid_expensive_parser: str = "vlm"
    hybrid_quality_threshold: str = "medium"

    # --- LLM evaluation (post-parse classification & rule verification) ---
    llm_classification_enabled: bool = True
    llm_evaluation_enabled: bool = True
    evaluation_model: str = "openai/gpt-4o-mini"
    evaluation_fallback_model: str = "groq/llama-3.1-8b-instant"
    evaluation_temperature: float = 0.1
    evaluation_max_tokens: int = 2048

    model_config = {
        "env_prefix": "PARSER_",
        "env_file": str(_PROJECT_ROOT / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


# Singleton
parser_config = ParserConfig()
