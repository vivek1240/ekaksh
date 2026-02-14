"""Async batch orchestrator with bounded concurrency."""

from __future__ import annotations

import asyncio
import random
from datetime import datetime
from uuid import uuid4

from v4.config.models import model_config
from v4.core.pipeline import ApplicationPipeline
from v4.models.domain import BatchRequest, BatchSummary
from v4.storage.repository import repository
from v4.storage.dead_letter import dead_letter_queue
from v4.utils.retry import TokenBucketRateLimiter


class BatchOrchestrator:
    def __init__(self, max_concurrency: int = 5) -> None:
        self.max_concurrency = max_concurrency
        self.pipeline = ApplicationPipeline()
        self.vlm_limiter = TokenBucketRateLimiter(rate=model_config.vlm_rpm_limit, period=60)
        self.max_attempts = model_config.retry_max_attempts
        self.base_delay = model_config.retry_base_delay
        self.max_delay = model_config.retry_max_delay

    async def process_batch(self, req: BatchRequest, batch_id: str | None = None) -> BatchSummary:
        batch = BatchSummary(
            batch_id=batch_id or f"BATCH-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{str(uuid4())[:8]}",
            created_at=datetime.utcnow(),
            total_applications=len(req.applications),
            completed=0,
            failed=0,
            pending=len(req.applications),
            status="processing",
        )
        repository.save_batch(batch)

        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def _run_one(app):
            async with semaphore:
                try:
                    result = await self._run_with_retry(app)
                    repository.save_result(result)
                    batch.completed += 1
                except Exception as exc:
                    batch.failed += 1
                    dead_letter_queue.put(
                        {
                            "batch_id": batch.batch_id,
                            "application_id": app.application_id,
                            "error": str(exc),
                        }
                    )
                finally:
                    batch.pending -= 1
                    repository.save_batch(batch)

        await asyncio.gather(*[_run_one(app) for app in req.applications])
        batch.status = "completed" if batch.failed == 0 else "completed_with_failures"
        repository.save_batch(batch)
        return batch

    async def _run_with_retry(self, app):
        attempt = 0
        while True:
            attempt += 1
            await self.vlm_limiter.acquire()
            try:
                return await self.pipeline.run(app)
            except Exception:
                if attempt >= self.max_attempts:
                    raise
                sleep_for = min(self.max_delay, self.base_delay * (2 ** (attempt - 1)))
                # jitter prevents synchronized retries
                sleep_for = sleep_for * (0.8 + random.random() * 0.4)
                await asyncio.sleep(sleep_for)


orchestrator = BatchOrchestrator()

