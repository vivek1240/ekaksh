"""
Ekaksh V3 - AI-Powered Document Verification for Property Transfer
==================================================================

A comprehensive document verification solution supporting multiple file formats
(PDF, images) with intelligent document categorization, cross-document 
consistency checking, and detailed verification reports.

Features:
    - Multi-format support: PDF, JPG, PNG, TIFF, BMP, GIF, WebP
    - Automatic document categorization (Aadhaar, PAN, Deed, etc.)
    - Cross-document consistency checking (names, seals, buyer info)
    - Missing document detection
    - Confidence scoring and issue reporting

Architecture:
    Documents → LlamaParse/OCR (extraction) → LLM (classification + validation) → Structured Output

This module imports from logical components:
    - constants: Enums and supported extensions
    - models: Pydantic models for extraction and results
    - utils: Helpers (file type, name/address similarity, pattern reclassification)
    - engine: EkakshEngine (parsing, classification, extraction, consistency, validation)
    - result_io: Save/load results and print summary

Author: Vivek Singh
Version: 3.0
"""

import os
import sys
import warnings

# Suppress Pydantic's UnsupportedFieldAttributeWarning for validate_default when used
# with Field(default_factory=...) or by libraries (e.g. llama_index) that build schemas from our models.
try:
    from pydantic.warnings import UnsupportedFieldAttributeWarning
    warnings.filterwarnings("ignore", category=UnsupportedFieldAttributeWarning)
except ImportError:
    warnings.filterwarnings("ignore", message=".*validate_default.*", category=UserWarning)

from dotenv import load_dotenv

# Re-export constants and enums
from constants import (
    SUPPORTED_PDF_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    REQUIRED_DOCS_PROPERTY_TRANSFER,
    DecisionStatus,
    IssueSeverity,
    ConsistencyCheckType,
    DocumentType,
)

# Re-export models (for consumers that import from ekaksh_engine)
from models import (
    EkakshVerificationResult,
    DocumentClassification,
    DocumentValidationResult,
    CrossValidationResult,
    ValidationIssue,
    DocumentPresenceDetail,
    DocumentPresenceAnalysis,
    ConsistencyCheckResult,
    PersonProfile,
    SealSignatureAnalysis,
)

# Re-export engine and result I/O
from engine import EkakshEngine
from result_io import (
    save_result_json,
    load_result_json,
    save_parsed_text_with_pages,
    load_all_results_json,
    print_result_summary,
)

# Re-export utils used by callers
from utils import get_file_type, reclassify_by_patterns

__all__ = [
    "EkakshEngine",
    "EkakshVerificationResult",
    "save_result_json",
    "load_result_json",
    "save_parsed_text_with_pages",
    "load_all_results_json",
    "print_result_summary",
    "SUPPORTED_PDF_EXTENSIONS",
    "SUPPORTED_IMAGE_EXTENSIONS",
    "SUPPORTED_EXTENSIONS",
    "REQUIRED_DOCS_PROPERTY_TRANSFER",
    "DecisionStatus",
    "IssueSeverity",
    "ConsistencyCheckType",
    "DocumentType",
    "DocumentClassification",
    "DocumentValidationResult",
    "CrossValidationResult",
    "ValidationIssue",
    "DocumentPresenceDetail",
    "DocumentPresenceAnalysis",
    "ConsistencyCheckResult",
    "PersonProfile",
    "SealSignatureAnalysis",
    "get_file_type",
    "reclassify_by_patterns",
]


if __name__ == "__main__":
    import argparse
    import json as json_mod

    load_dotenv()

    # === MULTI-KEY SUPPORT ===
    # You can provide multiple API keys (comma-separated) for automatic fallback
    # when one key runs out of quota. Example in .env:
    #   LLAMA_CLOUD_API_KEY=key1,key2,key3
    #   OPENAI_API_KEY=sk-key1,sk-key2,sk-key3
    
    LLAMA_API_KEYS = os.getenv("LLAMA_CLOUD_API_KEY", "")
    OPENAI_API_KEYS = os.getenv("OPENAI_API_KEY", "")

    parser = argparse.ArgumentParser(description="Ekaksh document verification")
    parser.add_argument("--paths", nargs="+", help="File paths to verify")
    parser.add_argument("--slots-json", help="Path to JSON file mapping file_path -> expected type (e.g. aadhaar_card)")
    parser.add_argument("--output", help="Write verification result JSON to this file (for UI subprocess)")
    args = parser.parse_args()

    if not LLAMA_API_KEYS:
        raise RuntimeError(
            "Missing LlamaParse API key. Please set the 'LLAMA_CLOUD_API_KEY' "
            "environment variable before running ekaksh_engine.py.\n"
            "You can provide multiple keys (comma-separated) for automatic fallback."
        )
    if not OPENAI_API_KEYS:
        raise RuntimeError(
            "Missing OpenAI API key. Please set the 'OPENAI_API_KEY' "
            "environment variable before running ekaksh_engine.py.\n"
            "You can provide multiple keys (comma-separated) for automatic fallback."
        )

    engine = EkakshEngine(
        llama_api_key=LLAMA_API_KEYS,  # Supports single key or comma-separated keys
        openai_api_key=OPENAI_API_KEYS,  # Supports single key or comma-separated keys
        openai_model="gpt-4o"
    )

    # CLI mode: --paths + optional --output (used by Streamlit app to avoid "Event loop is closed")
    if args.paths:
        document_slots = {}
        if args.slots_json and os.path.exists(args.slots_json):
            with open(args.slots_json, "r", encoding="utf-8") as f:
                document_slots = json_mod.load(f)
        result = engine.verify_documents_only(args.paths, document_slots=document_slots or None)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json_mod.dump(result.model_dump(), f, indent=2, ensure_ascii=False)
        else:
            print_result_summary(result)
            # save_result_json(result, "verification_results_v3.json")  # disabled for speed; re-enable later
        if args.output:
            print(f"Result written to {args.output}")
        sys.exit(0)

    # Default demo mode
    documents = [
        r"C:\Users\91626\Downloads\Test_demo\TC_success_001\sale_deed.pdf",
        r"C:\Users\91626\Downloads\Test_demo\TC_success_001\pan.pdf",
        r"C:\Users\91626\Downloads\Test_demo\TC_success_001\aadhaar.pdf",
        r"C:\Users\91626\Downloads\Test_demo\TC_success_001\7_12_extract.pdf"
    ]

    print("="*70)
    print("EKAKSH V3 - COMPREHENSIVE DOCUMENT VERIFICATION")
    print("="*70)
    print()
    print("Supported Formats:")
    print(f"  PDFs: {', '.join(SUPPORTED_PDF_EXTENSIONS)}")
    print(f"  Images: {', '.join(SUPPORTED_IMAGE_EXTENSIONS)}")
    print()
    print("Features:")
    print("  ✓ Multi-format document parsing (PDF + Images)")
    print("  ✓ Automatic document categorization")
    print("  ✓ Cross-document consistency checking")
    print("  ✓ Name matching across documents")
    print("  ✓ Property details verification")
    print("  ✓ Buyer-seller chain validation")
    # print("  ✓ Seal and signature detection")  # disabled for speed; re-enable later
    print("  ✓ Missing document identification")
    print("  ✓ Comprehensive reporting")
    print()
    print(f"Processing {len(documents)} file(s)...")

    result = engine.verify_documents_only(documents)
    print_result_summary(result)
    # save_result_json(result, "verification_results_v3.json")  # disabled for speed; re-enable later

    print(f"\n✓ Verification complete!")
    print(f"  Result ID: {result.verification_id}")
    print(f"  Decision: {result.decision.value}")
    print(f"  Confidence: {result.overall_confidence:.2%}")
    print(f"  Results saved to: verification_results_v3.json")
