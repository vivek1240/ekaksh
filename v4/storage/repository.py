"""Repository abstraction with in-memory + JSON persistence (Phase 1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, Optional

from v4.models.verification import VerificationResult
from v4.models.domain import BatchSummary


class Repository(Protocol):
    def save_result(self, result: VerificationResult) -> None:
        ...

    def get_result(self, application_id: str) -> Optional[VerificationResult]:
        ...

    def save_batch(self, batch: BatchSummary) -> None:
        ...

    def get_batch(self, batch_id: str) -> Optional[BatchSummary]:
        ...


class InMemoryRepository:
    def __init__(self, persist_path: str = "v4_data.json") -> None:
        self.persist_path = Path(persist_path)
        self.results: dict[str, VerificationResult] = {}
        self.batches: dict[str, BatchSummary] = {}
        self._load()

    def save_result(self, result: VerificationResult) -> None:
        self.results[result.application_id] = result
        self._persist()

    def get_result(self, application_id: str) -> Optional[VerificationResult]:
        return self.results.get(application_id)

    def save_batch(self, batch: BatchSummary) -> None:
        self.batches[batch.batch_id] = batch
        self._persist()

    def get_batch(self, batch_id: str) -> Optional[BatchSummary]:
        return self.batches.get(batch_id)

    def _persist(self) -> None:
        payload = {
            "results": {k: v.model_dump(mode="json") for k, v in self.results.items()},
            "batches": {k: v.model_dump(mode="json") for k, v in self.batches.items()},
        }
        self.persist_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load(self) -> None:
        if not self.persist_path.exists():
            return
        try:
            payload = json.loads(self.persist_path.read_text(encoding="utf-8"))
            for k, v in payload.get("results", {}).items():
                self.results[k] = VerificationResult(**v)
            for k, v in payload.get("batches", {}).items():
                self.batches[k] = BatchSummary(**v)
        except Exception:
            # Corrupt persistence file should not block server startup.
            self.results = {}
            self.batches = {}


repository = InMemoryRepository()

