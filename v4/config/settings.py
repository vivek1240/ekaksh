"""Ekaksh V4 — Global application settings.

Loaded from environment variables and/or .env file.
"""

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings


# Resolve the project root (workspace directory)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # ekaksh/


class Settings(BaseSettings):
    """Top-level application settings."""

    # --- Project paths ---
    project_root: Path = _PROJECT_ROOT
    categories_dir: Path = Path(__file__).resolve().parent / "categories"

    # --- API Keys ---
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    llama_cloud_api_key: str = Field(default="", alias="LLAMA_CLOUD_API_KEY")

    # --- Server ---
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # --- Logging ---
    log_level: str = "INFO"
    log_json: bool = True

    model_config = {
        "env_file": str(_PROJECT_ROOT / ".env"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


# Singleton — import this instance everywhere
settings = Settings()
