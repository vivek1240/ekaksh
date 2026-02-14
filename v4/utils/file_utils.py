"""File utilities for V4."""

from __future__ import annotations

import os
from pathlib import Path

from v4.models.enums import SUPPORTED_PDF_EXTENSIONS, SUPPORTED_IMAGE_EXTENSIONS


def get_file_type(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    if ext in SUPPORTED_PDF_EXTENSIONS:
        return "pdf"
    if ext in SUPPORTED_IMAGE_EXTENSIONS:
        return "image"
    return "unsupported"


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)

