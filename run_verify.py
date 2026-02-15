"""
Run the verification pipeline from a path — no API, no server.

Usage:
  # Test folder: run pipeline for every application (each subfolder = one application)
  python run_verify.py test_demo
  python run_verify.py test_demo --out-dir results

  # Single application folder: all files inside = one application
  python run_verify.py test_demo/TC_success_001

  # Single file: one document (multi-page PDFs segmented automatically)
  python run_verify.py test_demo/TC_success_001/pan.pdf
"""

from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

import argparse
import asyncio
import base64
import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from v4.core.pipeline import ApplicationPipeline
from v4.models.domain import ApplicationRequest, DocumentInput

# Same persistence file as UI/API (repository)
V4_DATA_PATH = Path("v4_data.json")

# Extensions we treat as documents (match parser support)
SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp", ".gif", ".webp"}
CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def expected_type_from_filename(name: str) -> str | None:
    n = name.lower()
    if "pan" in n:
        return "pan_card"
    if "aadhaar" in n or "aadhar" in n:
        return "aadhaar_card"
    if "sale" in n:
        return "sale_deed"
    if "7_12" in n or "7-12" in n:
        return "property_card_7_12"
    if "encumbrance" in n:
        return "encumbrance_certificate"
    return None


def collect_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() in SUPPORTED_EXTENSIONS else []
    if path.is_dir():
        return sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
    return []


def list_application_folders(parent: Path) -> list[Path]:
    """Subfolders of parent that contain at least one supported document (each = one application)."""
    if not parent.is_dir():
        return []
    return sorted(
        p for p in parent.iterdir()
        if p.is_dir() and collect_files(p)
    )


def _print_recommendation_summary(
    summary: dict | None, recommendations: list | None, *, indent: str = ""
) -> None:
    """Print recommendation summary in simple, human-readable form (no rule codes)."""
    if not summary and not recommendations:
        print(f"{indent}recommendation_summary: no recommendations")
        return
    print(f"{indent}recommendation_summary:")
    if summary:
        total = summary.get("total_recommendations", 0)
        parts = []
        if summary.get("critical_count"):
            parts.append(f"{summary['critical_count']} critical")
        if summary.get("high_count"):
            parts.append(f"{summary['high_count']} high")
        if summary.get("medium_count"):
            parts.append(f"{summary['medium_count']} medium")
        if summary.get("low_count"):
            parts.append(f"{summary['low_count']} low")
        line = f"{total} issue(s) to fix" + (f" ({', '.join(parts)})" if parts else "") + "."
        if summary.get("estimated_fix_time") and summary["estimated_fix_time"] != "no action needed":
            line += f" Estimated fix time: {summary['estimated_fix_time']}."
        print(f"{indent}  {line}")
    if recommendations:
        for r in recommendations[:5]:
            title = r.get("title", "").strip()
            desc = (r.get("description") or "").strip()
            pri = r.get("priority", "")
            if title:
                print(f"{indent}  - [{pri}] {title}")
                if desc and desc != title and len(desc) < 120:
                    print(f"{indent}    → {desc}")
                elif desc and desc != title:
                    print(f"{indent}    → {desc[:117]}...")
        if len(recommendations) > 5:
            print(f"{indent}  ... and {len(recommendations) - 5} more (see JSON)")


def build_app(files: list[Path], application_id: str = "APP-PATH-001") -> ApplicationRequest:
    documents = []
    for i, p in enumerate(files):
        raw = p.read_bytes()
        content_type = CONTENT_TYPES.get(p.suffix.lower(), "application/octet-stream")
        documents.append(
            DocumentInput(
                document_id=f"doc-{i + 1}",
                filename=p.name,
                content_type=content_type,
                data=base64.b64encode(raw).decode("ascii"),
                expected_type=expected_type_from_filename(p.name),
            )
        )
    return ApplicationRequest(
        application_id=application_id,
        application_type="property_transfer",
        documents=documents,
    )


async def run_one(pipeline: ApplicationPipeline, app: ApplicationRequest) -> dict:
    """Run pipeline for one application; return result as dict for JSON save."""
    result = await pipeline.run(app)
    return result.model_dump(mode="json")


def update_v4_data_json(new_results: dict[str, dict], batch: dict | None = None) -> None:
    """Merge run results into v4_data.json in the same format as the UI/API."""
    payload = {"results": {}, "batches": {}}
    if V4_DATA_PATH.exists():
        try:
            data = json.loads(V4_DATA_PATH.read_text(encoding="utf-8"))
            payload["results"] = dict(data.get("results", {}))
            payload["batches"] = dict(data.get("batches", {}))
        except Exception:
            pass
    payload["results"].update(new_results)
    if batch is not None:
        payload["batches"][batch["batch_id"]] = batch
    V4_DATA_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print("Updated", V4_DATA_PATH)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run verification pipeline from a file or folder path")
    parser.add_argument("path", type=Path, help="Path to test folder (each subfolder = app), or to one app folder / file")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to save each result as <app_name>.json (only when path is test folder)")
    args = parser.parse_args()

    path = args.path.resolve()
    pipeline = ApplicationPipeline()

    # Single file → one document
    if path.is_file():
        files = collect_files(path)
        if not files:
            print("Unsupported file or not found:", path, file=sys.stderr)
            sys.exit(1)
        app = build_app(files, application_id=path.stem)
        result_dict = await run_one(pipeline, app)
        result = result_dict
        print("decision:", result.get("decision"))
        print("documents_detected:", result.get("documents_detected"))
        print("overall_score:", result.get("overall_score"))
        _print_recommendation_summary(result.get("recommendation_summary"), result.get("recommendations"))
        update_v4_data_json({path.stem: result_dict})
        if args.out_dir:
            args.out_dir.mkdir(parents=True, exist_ok=True)
            out_file = args.out_dir / f"{path.stem}.json"
            out_file.write_text(json.dumps(result_dict, indent=2, ensure_ascii=False), encoding="utf-8")
            print("Saved:", out_file)
        return

    # Directory: check for application subfolders (each subfolder with docs = one app)
    app_folders = list_application_folders(path)
    if app_folders:
        # Test folder mode: run every application
        out_dir = args.out_dir
        if out_dir:
            out_dir.mkdir(parents=True, exist_ok=True)
        print("Found", len(app_folders), "application(s):", [p.name for p in app_folders])
        print()
        all_results = {}
        for app_path in app_folders:
            files = collect_files(app_path)
            app_id = app_path.name
            app = build_app(files, application_id=app_id)
            print("---", app_id, "(" + str(len(files)) + " file(s)) ---")
            result_dict = await run_one(pipeline, app)
            all_results[app_id] = result_dict
            print("  decision:", result_dict.get("decision"))
            print("  documents_detected:", result_dict.get("documents_detected"))
            print("  overall_score:", result_dict.get("overall_score"))
            _print_recommendation_summary(result_dict.get("recommendation_summary"), result_dict.get("recommendations"), indent="  ")
            if out_dir:
                out_file = out_dir / f"{app_id}.json"
                out_file.write_text(json.dumps(result_dict, indent=2, ensure_ascii=False), encoding="utf-8")
                print("  saved:", out_file)
            print()
        batch = {
            "batch_id": f"BATCH-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}-{str(uuid4())[:8]}",
            "created_at": datetime.utcnow().isoformat(),
            "total_applications": len(app_folders),
            "completed": len(app_folders),
            "failed": 0,
            "pending": 0,
            "status": "completed",
        }
        update_v4_data_json(all_results, batch=batch)
        return

    # Single application folder: all files in path = one application
    files = collect_files(path)
    if not files:
        print("No supported files found at", path, file=sys.stderr)
        print("Supported:", ", ".join(sorted(SUPPORTED_EXTENSIONS)), file=sys.stderr)
        sys.exit(1)
    print("Documents:", len(files), "file(s):", [f.name for f in files])
    app = build_app(files, application_id=path.name)
    result_dict = await run_one(pipeline, app)
    print()
    print("decision:", result_dict.get("decision"))
    print("documents_detected:", result_dict.get("documents_detected"))
    print("documents_missing_critical:", result_dict.get("documents_missing_critical"))
    print("overall_score:", result_dict.get("overall_score"))
    _print_recommendation_summary(result_dict.get("recommendation_summary"), result_dict.get("recommendations"))
    update_v4_data_json({path.name: result_dict})
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out_file = args.out_dir / f"{path.name}.json"
        out_file.write_text(json.dumps(result_dict, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Full result saved to", out_file)


if __name__ == "__main__":
    asyncio.run(main())
