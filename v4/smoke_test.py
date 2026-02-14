"""Local smoke test for Ekaksh V4 pipeline (no external APIs required)."""

from __future__ import annotations

import asyncio
import base64

from v4.core.pipeline import ApplicationPipeline
from v4.models.domain import ApplicationRequest, DocumentInput


async def main() -> None:
    text = (
        "INCOME TAX DEPARTMENT\n"
        "ABCDE1234F\n"
        "UIDAI\n"
        "1234 5678 9012\n"
        "SALE DEED\n"
        "Survey Number: 123\n"
    )
    app = ApplicationRequest(
        application_id="smoke-v4-001",
        application_type="property_transfer",
        documents=[
            DocumentInput(
                document_id="doc-1",
                filename="sample.txt",
                content_type="text/plain",
                data=base64.b64encode(text.encode("utf-8")).decode("ascii"),
                expected_type="pan_card",
            )
        ],
    )
    result = await ApplicationPipeline().run(app)
    print("application_id:", result.application_id)
    print("decision:", result.decision.value)
    print("overall_score:", result.overall_score)
    print("documents_detected:", result.documents_detected)
    print("recommendations:", len(result.recommendations))


if __name__ == "__main__":
    asyncio.run(main())

