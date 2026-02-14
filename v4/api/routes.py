"""FastAPI route definitions for Ekaksh V4."""

from __future__ import annotations

import asyncio
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from v4.api.schemas import ApplicationRequestSchema, BatchRequestSchema
from v4.core.orchestrator import orchestrator
from v4.core.pipeline import ApplicationPipeline
from v4.models.domain import ApplicationRequest, DocumentInput, BatchRequest, BatchSummary
from v4.services.category_service import category_service
from v4.services.tracking_service import tracking_service
from v4.storage.repository import repository

router = APIRouter(prefix="/api/v1")
pipeline = ApplicationPipeline()


def _to_domain_application(req: ApplicationRequestSchema) -> ApplicationRequest:
    return ApplicationRequest(
        application_id=req.application_id,
        application_type=req.application_type,
        applicant_name=req.applicant_name,
        documents=[
            DocumentInput(
                document_id=d.document_id,
                filename=d.filename,
                content_type=d.content_type,
                data=d.data,
                expected_type=d.expected_type,
            )
            for d in req.documents
        ],
        metadata=req.metadata,
    )


@router.post("/applications/verify")
async def verify_application(req: ApplicationRequestSchema):
    app = _to_domain_application(req)
    result = await pipeline.run(app)
    repository.save_result(result)
    return result


@router.post("/applications/batch")
async def verify_batch(req: BatchRequestSchema):
    batch_req = BatchRequest(
        applications=[_to_domain_application(a) for a in req.applications],
        priority=req.priority,
        callback_url=req.callback_url,
    )
    # Pre-create a visible batch entry then process in background.
    batch = BatchSummary(
        batch_id=f"BATCH-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{str(uuid4())[:8]}",
        created_at=datetime.utcnow(),
        total_applications=len(batch_req.applications),
        completed=0,
        failed=0,
        pending=len(batch_req.applications),
        status="processing",
    )
    repository.save_batch(batch)

    async def _run():
        # Keep orchestrator's own batch processing result and mirror latest status.
        done = await orchestrator.process_batch(batch_req, batch_id=batch.batch_id)
        repository.save_batch(done)

    asyncio.create_task(_run())
    return {"batch_id": batch.batch_id, "total_applications": batch.total_applications, "status": batch.status}


@router.get("/batches/{batch_id}")
async def get_batch_status(batch_id: str):
    batch = repository.get_batch(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.get("/applications/{application_id}/result")
async def get_application_result(application_id: str):
    result = repository.get_result(application_id)
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    return result


@router.get("/applications/{application_id}/usage")
async def get_application_usage(application_id: str):
    return tracking_service.summarize(application_id)


@router.get("/categories")
async def list_categories():
    return category_service.list_categories()


@router.get("/categories/{category_id}/rules")
async def get_category_rules(category_id: str):
    try:
        cfg = category_service.get(category_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "category_id": cfg.category_id,
        "display_name": cfg.display_name,
        "version": cfg.version,
        "rules": [r.model_dump(mode="json") for r in cfg.rules],
    }

