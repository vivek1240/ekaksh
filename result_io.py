"""
Ekaksh - Save/load verification results and print summary.
"""
import os
import json
from datetime import datetime
from typing import Dict, Any, Optional

from models import EkakshVerificationResult


def save_result_json(result: EkakshVerificationResult, output_path: str):
    """
    Save verification result as JSON, appending to existing results.
    Previous results are preserved and organized by verification_id.
    """
    result_data = result.model_dump()
    verification_id = result.verification_id
    existing_results = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
                if isinstance(existing_data, dict):
                    existing_results = existing_data
                elif isinstance(existing_data, list):
                    for item in existing_data:
                        if isinstance(item, dict) and 'verification_id' in item:
                            existing_results[item['verification_id']] = item
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not read existing results file: {e}. Starting fresh.")
            existing_results = {}
    existing_results[verification_id] = result_data
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(existing_results, f, indent=2, ensure_ascii=False)


def load_result_json(verification_id: str, output_path: str) -> Optional[Dict[str, Any]]:
    """Load a specific verification result by verification_id from the JSON file."""
    if not os.path.exists(output_path):
        return None
    try:
        with open(output_path, 'r', encoding='utf-8') as f:
            existing_data = json.load(f)
            if isinstance(existing_data, dict):
                return existing_data.get(verification_id)
            elif isinstance(existing_data, list):
                for item in existing_data:
                    if isinstance(item, dict) and item.get('verification_id') == verification_id:
                        return item
    except (json.JSONDecodeError, IOError) as e:
        print(f"Error reading results file: {e}")
        return None
    return None


def save_parsed_text_with_pages(parsed_data: Dict[str, Any], file_path: str, output_dir: str = ".") -> str:
    """Save parsed text data with page numbers to a text file."""
    file_name = os.path.basename(file_path)
    file_base = os.path.splitext(file_name)[0]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_filename = f"parsed_text_{file_base}_{timestamp}.txt"
    output_path = os.path.join(output_dir, output_filename)
    pages = parsed_data.get("pages", [])
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            for page_info in pages:
                page_num = page_info.get("page_number", 0)
                page_text = page_info.get("text", "")
                f.write(f"Page {page_num}\n")
                if page_text:
                    f.write(page_text)
                f.write("\n\n")
        return output_path
    except Exception as e:
        print(f"  ⚠️  Error saving parsed text: {e}")
        return ""


def load_all_results_json(output_path: str) -> Dict[str, Dict[str, Any]]:
    """Load all verification results from the JSON file."""
    if not os.path.exists(output_path):
        return {}
    try:
        with open(output_path, 'r', encoding='utf-8') as f:
            existing_data = json.load(f)
            if isinstance(existing_data, dict):
                return existing_data
            elif isinstance(existing_data, list):
                results = {}
                for item in existing_data:
                    if isinstance(item, dict) and 'verification_id' in item:
                        results[item['verification_id']] = item
                return results
    except (json.JSONDecodeError, IOError) as e:
        print(f"Error reading results file: {e}")
        return {}
    return {}


def print_result_summary(result: EkakshVerificationResult):
    """Print a comprehensive human-readable summary of verification result."""
    print("\n" + "="*70)
    print("EKAKSH V3 - COMPREHENSIVE VERIFICATION RESULT")
    print("="*70)
    print(f"Verification ID: {result.verification_id}")
    print(f"Timestamp: {result.timestamp}")
    print(f"Processing Time: {result.processing_time_ms}ms")
    print(f"Files Processed: {result.total_files_processed}")
    print(f"Documents Detected: {result.total_documents_processed}")
    print("-"*70)
    decision_emoji = {"PASS": "✅", "NEEDS_CORRECTION": "⚠️", "REJECT": "❌", "MANUAL_REVIEW": "🔍"}
    emoji = decision_emoji.get(result.decision.value, "")
    print(f"DECISION: {emoji} {result.decision.value}")
    print(f"CONFIDENCE: {result.overall_confidence:.2%}")
    if hasattr(result, 'name_consistency_score') and result.name_consistency_score > 0:
        print(f"Name Consistency: {result.name_consistency_score:.2%}")
    if hasattr(result, 'property_consistency_score') and result.property_consistency_score > 0:
        print(f"Property Consistency: {result.property_consistency_score:.2%}")
    print("-"*70)
    if result.documents_present:
        print("\n📋 DOCUMENTS PRESENT:")
        for doc in result.documents_present:
            print(f"  ✓ {doc}")
    has_missing = (result.documents_missing_critical or result.documents_missing_important or
                   result.documents_missing_recommended or result.missing_documents)
    if has_missing:
        print("\n📄 MISSING DOCUMENTS:")
        if result.documents_missing_critical:
            print("  🔴 CRITICAL (Required):")
            for doc in result.documents_missing_critical:
                print(f"    - {doc}")
        if result.documents_missing_important:
            print("  🟠 IMPORTANT:")
            for doc in result.documents_missing_important:
                print(f"    - {doc}")
        if result.documents_missing_recommended:
            print("  🟡 RECOMMENDED:")
            for doc in result.documents_missing_recommended:
                print(f"    - {doc}")
        if result.missing_documents and not result.documents_missing_critical:
            for doc in result.missing_documents:
                print(f"  - {doc}")
    print("-"*70)
    if result.person_profiles:
        print("\n👤 PERSON PROFILES:")
        for profile in result.person_profiles:
            if isinstance(profile, dict):
                role = profile.get('role', 'Unknown')
                name = profile.get('canonical_name', 'Unknown')
                name_score = profile.get('name_consistency_score', 0)
                ids = profile.get('id_documents', {})
                print(f"  {role.upper()}: {name}")
                print(f"    Name consistency: {name_score:.2%}")
                if ids:
                    for id_type, id_num in ids.items():
                        print(f"    {id_type}: {id_num}")
    if result.consistency_checks:
        print("\n🔗 CONSISTENCY CHECKS:")
        consistent_count = sum(1 for c in result.consistency_checks if c.get('is_consistent', False))
        total_count = len(result.consistency_checks)
        print(f"  Passed: {consistent_count}/{total_count}")
        failed_checks = [c for c in result.consistency_checks if not c.get('is_consistent', True)]
        if failed_checks:
            print("  Failed checks:")
            for check in failed_checks[:5]:
                print(f"    [{check.get('severity', 'MEDIUM')}] {check.get('check_type', 'unknown')}: {check.get('issue_description', 'No description')}")
    if result.whats_good:
        print("\n✅ WHAT'S GOOD:")
        for item in result.whats_good[:10]:
            print(f"  • {item}")
    if result.whats_missing:
        print("\n📭 WHAT'S MISSING:")
        for item in result.whats_missing[:10]:
            print(f"  • {item}")
    if result.whats_wrong:
        print("\n❌ WHAT'S WRONG:")
        for item in result.whats_wrong[:10]:
            print(f"  • {item}")
    if result.all_issues:
        print(f"\n⚠️ ALL ISSUES ({len(result.all_issues)}):")
        if result.issues_by_severity:
            parts = [f"{count} {sev}" for sev, count in result.issues_by_severity.items() if count > 0]
            print(f"  Summary: {', '.join(parts)}")
        for issue in result.all_issues:
            print(f"  [{issue.severity.value}] {issue.issue_type}")
            print(f"    → {issue.description}")
            if issue.recommendation_en:
                print(f"    → Fix: {issue.recommendation_en}")
            print()
    else:
        print("\n✅ No issues found!")
    if result.document_results:
        print("-"*70)
        print("\n📄 DOCUMENT RESULTS:")
        for doc in result.document_results:
            match_icon = "✓" if doc.type_match else "✗"
            print(f"  {match_icon} {doc.document_id}")
            print(f"    File: {doc.file_name}")
            print(f"    Type: {doc.detected_type.value} (confidence: {doc.confidence_scores.overall:.2f})")
            if doc.issues:
                print(f"    Issues: {len(doc.issues)}")
    print("-"*70)
    print("\n📝 SUMMARY:")
    print(f"  English: {result.summary_en}")
    if result.reasoning_chain:
        print("-"*70)
        print("\n🔍 REASONING CHAIN (Audit Trail):")
        for idx, step in enumerate(result.reasoning_chain[:10], 1):
            print(f"  {idx}. {step}")
    print("\n" + "="*70)
