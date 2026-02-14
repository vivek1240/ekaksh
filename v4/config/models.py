"""Ekaksh V4 — LiteLLM model registry.

Centralised model configuration.  Change providers by updating env vars —
LiteLLM routes via the ``provider/model`` prefix convention.
"""

from pydantic import Field
from pydantic_settings import BaseSettings

from v4.config.settings import _PROJECT_ROOT


class ModelConfig(BaseSettings):
    """VLM + LLM model configuration with rate-limit awareness."""

    # --- VLM (Document Parsing) ---
    vlm_model: str = "groq/meta-llama/llama-4-scout-17b-16e-instruct"
    vlm_fallback_model: str = "groq/meta-llama/llama-4-maverick-17b-128e-instruct"
    vlm_models: list[str] = [
        "groq/meta-llama/llama-4-scout-17b-16e-instruct",
        "groq/meta-llama/llama-4-maverick-17b-128e-instruct",
        "openai/gpt-4o",
    ]
    vlm_temperature: float = 0.0
    vlm_max_tokens: int = 4096

    # --- LLM (Validation + Recommendations) ---
    llm_model: str = "groq/llama-3.3-70b-versatile"
    llm_fallback_model: str = "groq/deepseek-r1-distill-llama-70b"
    llm_models: list[str] = [
        "groq/llama-3.3-70b-versatile",
        "groq/deepseek-r1-distill-llama-70b",
        "openai/gpt-4o-mini",
    ]
    llm_temperature: float = 0.0
    llm_max_tokens: int = 8192

    # --- Rate Limits ---
    max_concurrent_vlm_calls: int = 5
    max_concurrent_llm_calls: int = 5
    vlm_rpm_limit: int = 30
    llm_rpm_limit: int = 30
    retry_max_attempts: int = 3
    retry_base_delay: float = 1.0
    retry_max_delay: float = 60.0

    # --- API Keys (read from env) ---
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")

    model_config = {
        "env_file": str(_PROJECT_ROOT / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


# Singleton
model_config = ModelConfig()
