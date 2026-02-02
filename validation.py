"""
Ekaksh - LLM-based document verification with embedded rules.
All verification logic is handled by the LLM using clear, explicit rules.
"""
import json
from datetime import datetime
from typing import Dict, Any, List

from llama_index.program.openai import OpenAIPydanticProgram

from models import (
    DocumentClassification,
    EkakshVerificationResult,
    RuleCheckResult,
)


# ============================================================================
# VERIFICATION RULES - These are passed to the LLM
# ============================================================================

VERIFICATION_RULES = """
## VERIFICATION RULES FOR PROPERTY TRANSFER

You must check each rule below and report PASS, FAIL, or CANNOT_VERIFY for each.

### RULE 1: Required Documents Present (CRITICAL)
Check if these documents are present:
- **CRITICAL (must have all):** Sale Deed, Aadhaar Card, PAN Card
- **IMPORTANT (should have):** 7/12 Extract (Property Card)
- If ANY critical document is missing → FAIL with CRITICAL severity
- If important documents missing → FAIL with HIGH severity

### RULE 2: Buyer Identity Verification (CRITICAL)
The buyer's identity must be consistent across documents:
- Name on Aadhaar Card should match the BUYER name in Sale Deed
- Name on PAN Card should match the BUYER name in Sale Deed
- Allow for minor variations: initials (R. Kumar = Ramesh Kumar), titles (Mr./Shri), spelling variations
- Transliteration differences are acceptable (राजेश = Rajesh)
- If names are clearly different persons → FAIL with CRITICAL severity
- If names have minor discrepancies but likely same person → PASS with note

### RULE 3: Property Details Consistency (CRITICAL)
Property information must match across documents:
- Survey/Gat number in Sale Deed should match 7/12 Extract
- Property description/location should be consistent
- If survey numbers don't match → FAIL with CRITICAL severity
- If property descriptions are inconsistent → FAIL with HIGH severity

### RULE 4: Ownership Chain Verification (CRITICAL)
The seller must have the right to sell:
- Seller name in Sale Deed should match Owner name in 7/12 Extract
- This confirms the seller actually owns the property being sold
- Allow for name variations: initials, titles, spelling, transliteration (same as Rule 2)
- If names match (even with minor variations) → PASS
- If seller is clearly a different person from owner → FAIL with CRITICAL severity
- NOTE: If "Mahesh Kulkarni" is both seller and owner, that's a PASS (same person)

### RULE 5: ID Document Validity (HIGH)
Identity documents should be valid:
- Aadhaar number format: 12 digits (XXXX XXXX XXXX)
- PAN number format: 5 letters + 4 digits + 1 letter (ABCDE1234F)
- If format is invalid → FAIL with HIGH severity

### RULE 6: Document Completeness (MEDIUM)
Check if key information is extractable:
- Sale Deed should have: buyer name, seller name, property description, registration details
- 7/12 should have: owner name, survey number, location details
- If critical fields are missing/unreadable → FAIL with MEDIUM severity

## DECISION CRITERIA

Based on rule check results, decide:
- **PASS**: All CRITICAL rules pass, no HIGH severity failures
- **NEEDS_CORRECTION**: Minor issues (MEDIUM/LOW severity only), can be fixed
- **REJECT**: Any CRITICAL rule fails, or multiple HIGH severity failures
- **MANUAL_REVIEW**: Conflicting information, unclear documents, or edge cases
"""


class ValidationMixin:
    """Mixin for LLM-based document verification. Requires self.llm."""

    def verify_documents_with_rules(
        self,
        document_extractions: Dict[str, Any],
        document_classifications: Dict[str, DocumentClassification],
        documents_present: List[str],
        missing_critical: List[str],
        missing_important: List[str],
    ) -> EkakshVerificationResult:
        """
        Verify documents using LLM with embedded rules.
        The LLM performs all comparisons, decisions, and generates recommendations.
        
        Args:
            document_extractions: Extracted data from each document
            document_classifications: Classification results for each document
            documents_present: List of document types detected
            missing_critical: List of missing critical documents
            missing_important: List of missing important documents
            
        Returns:
            EkakshVerificationResult with complete verification details
        """
        
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=EkakshVerificationResult,
            llm=self.llm,
            prompt_template_str="""
You are Ekaksh (एकाक्ष), an AI document verification system for property transfers in India.

{verification_rules}

---

## DOCUMENTS PROVIDED

### Documents Present:
{documents_present}

### Missing Critical Documents:
{missing_critical}

### Missing Important Documents:
{missing_important}

### Extracted Data from Each Document:
{document_extractions}

### Document Classifications:
{document_classifications}

---

## YOUR TASK

1. **Check each rule** from the VERIFICATION RULES above
2. For each rule, provide a RuleCheckResult with:
   - rule_name: Name of the rule
   - rule_description: What it checks
   - status: "PASS", "FAIL", or "CANNOT_VERIFY"
   - severity: CRITICAL, HIGH, MEDIUM, or LOW
   - findings: Detailed explanation of what you found
   - values_compared: The actual values you compared (if applicable)
   - recommendation: Specific action to fix the issue (if failed)

3. **Make a decision**: PASS, NEEDS_CORRECTION, REJECT, or MANUAL_REVIEW

4. **Provide clear summaries** in English, Marathi, and Hindi

5. **IMPORTANT - Provide DETAILED, ACTIONABLE items for whats_good, whats_missing, whats_wrong:**

   For **whats_wrong**, each item MUST include:
   - What exactly is wrong (the specific issue)
   - The actual mismatched values (e.g., "Name in Aadhaar: 'Ramesh Kumar' vs Name in Sale Deed: 'R. K. Sharma'")
   - A specific action to fix it
   
   Example format for whats_wrong:
   - "❌ BUYER NAME MISMATCH: Aadhaar shows 'Priya Sharma' but Sale Deed shows 'Priya S. Deshmukh'. → Action: Verify if this is the same person. If yes, get an affidavit for name change. If not, upload correct Aadhaar."
   - "❌ OWNERSHIP CHAIN BROKEN: Seller 'Vijay Rao' in Sale Deed doesn't match Owner 'Neha Sharma' in 7/12 Extract. → Action: The seller must be the registered owner. Either get updated 7/12 showing Vijay Rao as owner, or verify the chain of ownership documents."
   - "❌ SURVEY NUMBER MISMATCH: Sale Deed mentions 'Survey 123/A' but 7/12 shows 'Survey 456/B'. → Action: Verify the correct survey number and ensure both documents refer to the same property."

   For **whats_good**, be specific:
   - "✓ Buyer identity verified: 'Neha Sharma' matches across Aadhaar, PAN, and Sale Deed"
   - "✓ Property details consistent: Survey No. 456/8 matches in Sale Deed and 7/12 Extract"

6. **Identify the key persons**:
   - buyer_name: The buyer's name (from Sale Deed / identity docs)
   - seller_name: The seller's name (from Sale Deed)
   - property_owner_name: The owner's name (from 7/12 Extract)

## IMPORTANT GUIDELINES

- Be thorough but practical - minor name variations (initials, titles) are OK
- Transliteration differences are acceptable (Hindi ↔ English)
- Focus on whether documents represent the same person/property
- Provide SPECIFIC, ACTIONABLE recommendations for any failures
- Make whats_wrong items detailed and actionable (not just "Name mismatch" - explain WHAT doesn't match and HOW to fix it)
- Generate a unique verification_id: EKA-{{timestamp}}-{{random_4_digits}}

Current timestamp: {timestamp}
"""
        )
        
        timestamp = datetime.now().isoformat()
        
        # Prepare data for LLM - truncate large text fields
        def truncate_extraction(extraction: Dict[str, Any], max_len: int = 500) -> Dict[str, Any]:
            """Truncate large text fields to reduce prompt size"""
            truncated = {}
            for key, value in extraction.items():
                if isinstance(value, str) and len(value) > max_len:
                    truncated[key] = value[:max_len] + "..."
                elif key in ['raw_text', 'original_text']:
                    truncated[key] = f"[{len(value)} chars]" if isinstance(value, str) else value
                else:
                    truncated[key] = value
            return truncated
        
        truncated_extractions = {
            k: truncate_extraction(v) if isinstance(v, dict) else v 
            for k, v in document_extractions.items()
        }
        
        # Call LLM with all rules and data
        result = program(
            verification_rules=VERIFICATION_RULES,
            documents_present=json.dumps(documents_present, indent=2),
            missing_critical=json.dumps(missing_critical) if missing_critical else "None",
            missing_important=json.dumps(missing_important) if missing_important else "None",
            document_extractions=json.dumps(truncated_extractions, indent=2, ensure_ascii=False),
            document_classifications=json.dumps(
                {k: v.model_dump() for k, v in document_classifications.items()}, 
                indent=2
            ),
            timestamp=timestamp
        )
        
        # Enrich with missing document info
        result.documents_present = documents_present
        result.documents_missing_critical = missing_critical
        result.documents_missing_important = missing_important
        
        # Count issues by severity from rule checks
        severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for check in result.rule_checks:
            if check.status == "FAIL":
                severity_val = check.severity.value if hasattr(check.severity, 'value') else str(check.severity)
                if severity_val in severity_counts:
                    severity_counts[severity_val] += 1
        result.issues_by_severity = severity_counts
        
        # ================================================================
        # POST-PROCESSING: Enforce decision consistency with rule results
        # The LLM sometimes returns PASS even when critical rules fail
        # ================================================================
        from constants import DecisionStatus
        
        critical_failures = severity_counts.get("CRITICAL", 0)
        high_failures = severity_counts.get("HIGH", 0)
        medium_failures = severity_counts.get("MEDIUM", 0)
        
        # Determine correct decision based on rule check results
        if critical_failures > 0:
            # Any CRITICAL failure = REJECT
            correct_decision = DecisionStatus.REJECT
            # Adjust confidence - critical failures are serious
            result.overall_confidence = max(0.1, result.overall_confidence - (critical_failures * 0.3))
        elif high_failures >= 2:
            # Multiple HIGH failures = REJECT
            correct_decision = DecisionStatus.REJECT
            result.overall_confidence = max(0.2, result.overall_confidence - (high_failures * 0.15))
        elif high_failures == 1:
            # Single HIGH failure = NEEDS_CORRECTION
            correct_decision = DecisionStatus.NEEDS_CORRECTION
            result.overall_confidence = max(0.4, result.overall_confidence - 0.2)
        elif medium_failures > 0:
            # Only MEDIUM failures = NEEDS_CORRECTION
            correct_decision = DecisionStatus.NEEDS_CORRECTION
            result.overall_confidence = max(0.6, result.overall_confidence - (medium_failures * 0.1))
        else:
            # No failures = PASS
            correct_decision = DecisionStatus.PASS
        
        # Override LLM decision if it's inconsistent
        if result.decision != correct_decision:
            print(f"  [!] Correcting decision: LLM said {result.decision.value}, but rules require {correct_decision.value}")
            print(f"      Critical failures: {critical_failures}, High failures: {high_failures}, Medium failures: {medium_failures}")
            result.decision = correct_decision
        
        # Compute consistency scores from rule checks for backward compatibility
        name_checks = [c for c in result.rule_checks if "identity" in c.rule_name.lower() or "name" in c.rule_name.lower()]
        property_checks = [c for c in result.rule_checks if "property" in c.rule_name.lower() or "ownership" in c.rule_name.lower()]
        
        passed_name = sum(1 for c in name_checks if c.status == "PASS")
        passed_property = sum(1 for c in property_checks if c.status == "PASS")
        
        result.name_consistency_score = passed_name / len(name_checks) if name_checks else 1.0
        result.property_consistency_score = passed_property / len(property_checks) if property_checks else 1.0
        
        return result

    # Keep the old method for backward compatibility but have it call the new one
    def validate_consistency_and_generate_result(
        self,
        document_extractions: Dict[str, Any],
        document_classifications: Dict[str, DocumentClassification],
        document_presence: Any,  # DocumentPresenceAnalysis
        file_paths: Dict[str, str],
        consistency_results: List[Any],  # Not used in new approach
        person_profiles: List[Any],  # Not used in new approach
        presence_details: List[Any],
        missing_critical: List[str],
        missing_important: List[str],
        missing_recommended: List[str],
        seal_analyses: List[Any],
        name_consistency_score: float,  # Not used - computed by LLM
        property_consistency_score: float  # Not used - computed by LLM
    ) -> EkakshVerificationResult:
        """
        Legacy method - redirects to new LLM-based verification.
        Kept for backward compatibility with existing engine code.
        """
        # Get documents present from classifications
        documents_present = list(set(
            c.detected_type.value for c in document_classifications.values() 
            if c.detected_type.value != "unknown"
        ))
        
        # Call the new LLM-based verification
        result = self.verify_documents_with_rules(
            document_extractions=document_extractions,
            document_classifications=document_classifications,
            documents_present=documents_present,
            missing_critical=missing_critical,
            missing_important=missing_important,
        )
        
        # Add legacy fields for backward compatibility
        result.documents_missing_recommended = missing_recommended
        result.document_presence_details = [d.model_dump() if hasattr(d, 'model_dump') else d for d in presence_details]
        result.seal_signature_analysis = [s.model_dump() if hasattr(s, 'model_dump') else s for s in seal_analyses]
        
        # Build person profiles from identified names
        person_profiles_data = []
        if result.buyer_name:
            person_profiles_data.append({
                "role": "buyer",
                "canonical_name": result.buyer_name,
                "name_consistency_score": result.name_consistency_score,
                "names_found": {},
                "id_documents": {},
                "addresses_found": {},
                "address_consistency_score": 1.0
            })
        if result.seller_name:
            person_profiles_data.append({
                "role": "seller", 
                "canonical_name": result.seller_name,
                "name_consistency_score": 1.0,
                "names_found": {},
                "id_documents": {},
                "addresses_found": {},
                "address_consistency_score": 1.0
            })
        result.person_profiles = person_profiles_data
        
        return result
