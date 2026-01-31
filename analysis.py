"""
Ekaksh - Document presence analysis.
"""
import json
from typing import Dict, Any, List, Tuple

from llama_index.program.openai import OpenAIPydanticProgram

from constants import REQUIRED_DOCS_PROPERTY_TRANSFER
from models import (
    DocumentClassification,
    DocumentPresenceAnalysis,
    DocumentPresenceDetail,
)


class AnalysisMixin:
    """Mixin for document presence analysis. Requires self.llm."""

    def analyze_document_presence_detailed(
        self,
        document_classifications: Dict[str, DocumentClassification],
        document_extractions: Dict[str, Any]
    ) -> Tuple[List[DocumentPresenceDetail], List[str], List[str], List[str]]:
        """
        Detailed analysis of document presence.
        
        Returns:
            Tuple of (presence_details, missing_critical, missing_important, missing_recommended)
        """
        presence_details = []
        present_types = set()
        
        # Analyze each processed document
        for doc_key, classification in document_classifications.items():
            doc_type = classification.detected_type.value
            present_types.add(doc_type)
            
            # Get source info
            extraction = document_extractions.get(doc_key, {})
            source_pages = extraction.get('source_pages', []) if isinstance(extraction, dict) else []
            
            detail = DocumentPresenceDetail(
                document_type=doc_type,
                is_present=True,
                confidence=classification.confidence,
                file_source=doc_key,
                page_numbers=source_pages,
                quality_score=classification.confidence,  # Using confidence as quality proxy
                issues=classification.quality_issues or []
            )
            presence_details.append(detail)
        
        # Determine missing documents
        required = REQUIRED_DOCS_PROPERTY_TRANSFER
        
        missing_critical = [
            doc.value for doc in required['critical']
            if doc.value not in present_types
        ]
        
        missing_important = [
            doc.value for doc in required['important']
            if doc.value not in present_types
        ]
        
        missing_recommended = [
            doc.value for doc in required['recommended']
            if doc.value not in present_types
        ]
        
        # Add entries for missing documents
        for doc_type in missing_critical + missing_important + missing_recommended:
            detail = DocumentPresenceDetail(
                document_type=doc_type,
                is_present=False,
                confidence=0.0,
                quality_score=0.0,
                issues=["Document not provided"]
            )
            presence_details.append(detail)
        
        return presence_details, missing_critical, missing_important, missing_recommended
    
    def analyze_document_presence(
        self,
        document_classifications: Dict[str, DocumentClassification],
        document_extractions: Dict[str, Any]
    ) -> DocumentPresenceAnalysis:
        """Analyze which documents are present and which are relevant for property transfer"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DocumentPresenceAnalysis,
            llm=self.llm,
            prompt_template_str="""
            You are analyzing a set of documents submitted for property transfer verification in Maharashtra, India.
            
            ## Document Classifications:
            {document_classifications}
            
            ## Extracted Data Summary:
            {document_extractions_summary}
            
            ## Your Task:
            Analyze which documents are present and determine:
            
            1. **Documents Present**: List all document types that were successfully detected and classified
            2. **Documents Relevant**: Identify which documents are relevant for property transfer verification
               - Relevant documents include: sale_deed, property_card_7_12, aadhaar_card, pan_card, 
                 encumbrance_certificate, property_tax_receipt, mutation_entry, noc_society
            3. **Documents Missing**: Identify critical documents that are missing for a complete property transfer verification
               - Typically required: sale_deed, property_card_7_12, aadhaar_card, pan_card
            4. **Documents Irrelevant**: Identify any documents that are not relevant for property transfer
               - Examples: random letters, unrelated certificates, etc.
            
            Provide clear analysis notes explaining your findings.
            """
        )
        
        # Create summary of extractions
        extractions_summary = {}
        for doc_type, extraction in document_extractions.items():
            if isinstance(extraction, dict):
                # Get key fields from each extraction
                if doc_type == "sale_deed":
                    extractions_summary[doc_type] = {
                        "buyer_name": extraction.get("buyer_name"),
                        "seller_name": extraction.get("seller_name"),
                        "property_description": extraction.get("property_description")[:200] if extraction.get("property_description") else None
                    }
                if doc_type == "property_card_7_12":
                    extractions_summary[doc_type] = {
                        "owner_name": extraction.get("owner_name"),
                        "survey_number": extraction.get("survey_number"),
                        "village": extraction.get("village")
                    }
                if doc_type == "aadhaar_card":
                    extractions_summary[doc_type] = {
                        "name": extraction.get("name"),
                        "aadhaar_number": extraction.get("aadhaar_number")
                    }
                if doc_type == "pan_card":
                    extractions_summary[doc_type] = {
                        "name": extraction.get("name"),
                        "pan_number": extraction.get("pan_number")
                    }
                else:
                    extractions_summary[doc_type] = "Data extracted"
            else:
                extractions_summary[doc_type] = str(extraction)[:200]
        
        return program(
            document_classifications=json.dumps(
                {k: v.model_dump() for k, v in document_classifications.items()},
                indent=2
            ),
            document_extractions_summary=json.dumps(extractions_summary, indent=2, ensure_ascii=False)
        )
