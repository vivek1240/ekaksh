"""Dead-letter queue for failed batch items."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import json


class DeadLetterQueue:
    def __init__(self, path: str = "v4_dead_letters.jsonl") -> None:
        self.path = Path(path)

    def put(self, payload: dict) -> None:
        payload = {"timestamp": datetime.utcnow().isoformat(), **payload}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")


dead_letter_queue = DeadLetterQueue()

