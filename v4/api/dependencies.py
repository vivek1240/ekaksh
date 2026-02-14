"""Shared API dependencies."""

from __future__ import annotations

from v4.storage.repository import repository


def get_repository():
    return repository

