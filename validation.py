"""
Ekaksh - Final validation and verification result generation.
"""
import json
from datetime import datetime
from typing import Dict, Any, List

from llama_index.program.openai import OpenAIPydanticProgram

from models import (
    DocumentClassification,
    DocumentPresenceAnalysis,
    DocumentPresenceDetail,
    ConsistencyCheckResult,
    PersonProfile,
    SealSignatureAnalysis,
    EkakshVerificationResult,
)


class ValidationMixin:
    """Mixin for generating final verification result. Requires self.llm."""

    def validate_consistency_and_generate_result(
        self,
        document_extractions: Dict[str, Any],
        document_classifications: Dict[str, DocumentClassification],
        document_presence: DocumentPresenceAnalysis,
        file_paths: Dict[str, str],
        consistency_results: List[ConsistencyCheckResult],
        person_profiles: List[PersonProfile],
        presence_details: List[DocumentPresenceDetail],
        missing_critical: List[str],
        missing_important: List[str],
        missing_recommended: List[str],
        seal_analyses: List[SealSignatureAnalysis],
        name_consistency_score: float,
        property_consistency_score: float
    ) -> EkakshVerificationResult:
        """
        Validate document consistency and generate comprehensive result.
        Uses pre-computed consistency checks and profiles for efficiency.
        """
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=EkakshVerificationResult,
            llm=self.llm,
            prompt_template_str="""
            You are Ekaksh (एकाक्ष), an AI document verification system for property transfers in India.
            Your task is to analyze documents, verify consistency, and provide a comprehensive report.
            
            ## Documents Processed:
            {documents_present}
            
            ## Extracted Data from Documents:
            {document_extractions}
            
            ## Document Classifications:
            {document_classifications}
            
            ## Pre-computed Consistency Check Results:
            {consistency_results}
            
            ## Person Profiles (Aggregated from documents):
            {person_profiles}
            
            ## Document Presence Details:
            - Missing Critical Documents: {missing_critical}
            - Missing Important Documents: {missing_important}
            - Missing Recommended Documents: {missing_recommended}
            
            ## Seal and Signature Analysis:
            {seal_analyses}
            
            ## Pre-computed Scores:
            - Name Consistency Score: {name_consistency_score:.2%}
            - Property Consistency Score: {property_consistency_score:.2%}
            
            ## Your Task:
            
            Based on all the above analysis, generate a comprehensive verification result with:
            
            1. **Decision**: 
               - PASS: All critical checks pass, name consistency > 85%, no missing critical docs
               - NEEDS_CORRECTION: Minor issues that can be fixed (typos, missing non-critical docs)
               - REJECT: Major inconsistencies, missing critical documents, or fraud indicators
               - MANUAL_REVIEW: Complex cases (conflicting info, partial matches)
            
            2. **Issues Found**: For each inconsistency from consistency_results, create a ValidationIssue
            
            3. **What's Good**: List all things that passed (matched names, present documents, valid seals)
            
            4. **What's Missing**: List missing documents with their importance level
            
            5. **What's Wrong**: List all inconsistencies and issues found
            
            6. **Summary Messages**: Clear summaries in English, Marathi, and Hindi
            
            7. **Reasoning Chain**: Step-by-step explanation of your decision
            
            ## Important Notes:
            - Use the pre-computed consistency scores and results
            - Generate unique verification_id: EKA-{timestamp}-{random_4_digits}
            - Count issues by severity for issues_by_severity field
            - Include all documents in documents_present list
            - Set total_documents_processed and total_files_processed counts
            
            Current timestamp: {timestamp}
            """
        )
        
        timestamp = datetime.now().isoformat()
        
        # Convert objects to JSON-serializable format
        consistency_json = [r.model_dump() for r in consistency_results] if consistency_results else []
        profiles_json = [p.model_dump() for p in person_profiles] if person_profiles else []
        seal_json = [s.model_dump() for s in seal_analyses] if seal_analyses else []
        
        # Truncate large fields to reduce prompt size and avoid timeouts
        def truncate_extraction(extraction: Dict[str, Any], max_text_len: int = 500) -> Dict[str, Any]:
            """Truncate large text fields in extraction to reduce prompt size"""
            truncated = {}
            for key, value in extraction.items():
                if isinstance(value, str) and len(value) > max_text_len:
                    truncated[key] = value[:max_text_len] + "..."
                elif key in ['raw_text', 'original_text']:
                    # Skip very large text fields entirely
                    truncated[key] = f"[{len(value)} chars - truncated]" if isinstance(value, str) else value
                else:
                    truncated[key] = value
            return truncated
        
        # Truncate extractions for the prompt
        truncated_extractions = {
            k: truncate_extraction(v) if isinstance(v, dict) else v 
            for k, v in document_extractions.items()
        }
        
        # Limit consistency results to most important ones (failed checks first)
        failed_checks = [c for c in consistency_json if not c.get('is_consistent', True)]
        passed_checks = [c for c in consistency_json if c.get('is_consistent', True)]
        # Include all failed + summary of passed
        limited_consistency = failed_checks + passed_checks[:5]  # All failed + up to 5 passed
        
        result = program(
            documents_present=json.dumps(list(document_extractions.keys()), indent=2),
            document_extractions=json.dumps(truncated_extractions, indent=2, ensure_ascii=False),
            document_classifications=json.dumps(
                {k: v.model_dump() for k, v in document_classifications.items()}, 
                indent=2
            ),
            consistency_results=json.dumps(limited_consistency, indent=2, ensure_ascii=False),
            person_profiles=json.dumps(profiles_json, indent=2, ensure_ascii=False),
            missing_critical=json.dumps(missing_critical),
            missing_important=json.dumps(missing_important),
            missing_recommended=json.dumps(missing_recommended),
            seal_analyses=json.dumps(seal_json, indent=2, ensure_ascii=False),
            name_consistency_score=name_consistency_score,
            property_consistency_score=property_consistency_score,
            timestamp=timestamp
        )
        
        # Enrich result with additional computed fields
        result.name_consistency_score = name_consistency_score
        result.property_consistency_score = property_consistency_score
        result.documents_missing_critical = missing_critical
        result.documents_missing_important = missing_important
        result.documents_missing_recommended = missing_recommended
        result.consistency_checks = consistency_json
        result.person_profiles = profiles_json
        result.seal_signature_analysis = seal_json
        result.document_presence_details = [d.model_dump() for d in presence_details]
        
        # Count issues by severity
        severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for issue in result.all_issues:
            if issue.severity.value in severity_counts:
                severity_counts[issue.severity.value] += 1
        result.issues_by_severity = severity_counts
        
        return result
