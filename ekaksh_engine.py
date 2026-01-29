"""
Ekaksh V1 - AI-Powered Document Verification for Property Transfer
==================================================================

A minimal viable solution using LlamaParse for document extraction 
and LLM for validation, confidence scoring, and recommendations.

Architecture:
    Document → LlamaParse (extraction) → LLM (validation) → Structured Output

Author: Vivek Singh
Version: 1.0
"""

import os
import json
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path
from enum import Enum

from pydantic import BaseModel, Field
from llama_parse import LlamaParse
from llama_index.llms.openai import OpenAI
from llama_index.program.openai import OpenAIPydanticProgram
from dotenv import load_dotenv


# ============================================================================
# ENUMS & CONSTANTS
# ============================================================================

class DecisionStatus(str, Enum):
    PASS = "PASS"
    NEEDS_CORRECTION = "NEEDS_CORRECTION"
    REJECT = "REJECT"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class IssueSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class DocumentType(str, Enum):
    SALE_DEED = "sale_deed"
    PROPERTY_CARD_7_12 = "property_card_7_12"
    ENCUMBRANCE_CERTIFICATE = "encumbrance_certificate"
    AADHAAR_CARD = "aadhaar_card"
    PAN_CARD = "pan_card"
    PROPERTY_TAX_RECEIPT = "property_tax_receipt"
    MUTATION_ENTRY = "mutation_entry"
    NOC_SOCIETY = "noc_society"
    UNKNOWN = "unknown"


# ============================================================================
# PYDANTIC MODELS - DOCUMENT EXTRACTION
# ============================================================================

class SaleDeedExtraction(BaseModel):
    """Extracted data from Sale Deed / विक्री करारनामा"""
    buyer_name: Optional[str] = Field(default=None, description="Name of the buyer/purchaser")
    seller_name: Optional[str] = Field(default=None, description="Name of the seller/vendor")
    property_description: Optional[str] = Field(default=None, description="Full property description including address")
    survey_number: Optional[str] = Field(default=None, description="Survey/Gat number if mentioned")
    consideration_amount: Optional[float] = Field(default=None, description="Sale consideration amount in INR")
    stamp_duty_paid: Optional[float] = Field(default=None, description="Stamp duty amount paid")
    registration_date: Optional[str] = Field(default=None, description="Date of registration")
    registration_number: Optional[str] = Field(default=None, description="Document registration number")
    sub_registrar_office: Optional[str] = Field(default=None, description="Sub-registrar office name")


class PropertyCard712Extraction(BaseModel):
    """Extracted data from 7/12 Extract / सातबारा उतारा"""
    owner_name: Optional[str] = Field(default=None, description="Current owner name as per record")
    survey_number: Optional[str] = Field(default=None, description="Survey number (गट नंबर)")
    hissa_number: Optional[str] = Field(default=None, description="Hissa/subdivision number if any")
    village: Optional[str] = Field(default=None, description="Village name (गाव)")
    taluka: Optional[str] = Field(default=None, description="Taluka name (तालुका)")
    district: Optional[str] = Field(default=None, description="District name (जिल्हा)")
    area_hectare: Optional[float] = Field(default=None, description="Area in hectares")
    area_sqft: Optional[float] = Field(default=None, description="Area in square feet")
    land_type: Optional[str] = Field(default=None, description="Type of land (Agricultural/Non-Agricultural)")
    khata_number: Optional[str] = Field(default=None, description="Khata number")
    mutation_entries: Optional[List[str]] = Field(default=None, description="Recent mutation entries")


class AadhaarExtraction(BaseModel):
    """Extracted data from Aadhaar Card"""
    name: Optional[str] = Field(default=None, description="Full name as on Aadhaar")
    aadhaar_number: Optional[str] = Field(default=None, description="Aadhaar number (masked or full)")
    address: Optional[str] = Field(default=None, description="Address on Aadhaar")
    dob: Optional[str] = Field(default=None, description="Date of birth")
    gender: Optional[str] = Field(default=None, description="Gender")


class PANExtraction(BaseModel):
    """Extracted data from PAN Card"""
    name: Optional[str] = Field(default=None, description="Name as on PAN")
    pan_number: Optional[str] = Field(default=None, description="PAN number")
    father_name: Optional[str] = Field(default=None, description="Father's name")
    dob: Optional[str] = Field(default=None, description="Date of birth")


class EncumbranceCertificateExtraction(BaseModel):
    """Extracted data from Encumbrance Certificate"""
    property_description: Optional[str] = Field(default=None, description="Property description")
    issue_date: Optional[str] = Field(default=None, description="Certificate issue date")
    search_period_from: Optional[str] = Field(default=None, description="Search period start date")
    search_period_to: Optional[str] = Field(default=None, description="Search period end date")
    encumbrance_status: Optional[str] = Field(default=None, description="Status - Clear or has encumbrances")
    encumbrance_details: Optional[List[str]] = Field(default=None, description="Details of any encumbrances found")
    issuing_authority: Optional[str] = Field(default=None, description="Issuing authority name")


class DocumentClassification(BaseModel):
    """Classification result for uploaded document"""
    detected_type: DocumentType = Field(description="Detected document type")
    confidence: float = Field(description="Classification confidence 0-1")
    language_detected: Optional[str] = Field(default=None, description="Primary language in document")
    is_readable: bool = Field(default=True, description="Whether document is readable")
    quality_issues: Optional[List[str]] = Field(default=None, description="Any quality issues detected")


# ============================================================================
# PYDANTIC MODELS - VALIDATION OUTPUT
# ============================================================================

class ValidationIssue(BaseModel):
    """Individual validation issue found"""
    issue_id: str = Field(description="Unique issue identifier")
    issue_type: str = Field(description="Type of issue (name_mismatch, amount_mismatch, etc.)")
    severity: IssueSeverity = Field(description="Severity level")
    field_name: str = Field(description="Field where issue was found")
    expected_value: Optional[str] = Field(default=None, description="Expected value")
    actual_value: Optional[str] = Field(default=None, description="Actual value found")
    description: str = Field(description="Human-readable description of the issue")
    recommendation_en: str = Field(description="Recommendation in English")
    # recommendation_mr: str = Field(description="Recommendation in Marathi")
    # recommendation_hi: str = Field(description="Recommendation in Hindi")


class DocumentConfidenceScores(BaseModel):
    """Confidence scores for a single document"""
    document_quality: float = Field(description="Image/scan quality score 0-1")
    document_relevance: float = Field(description="Is this the right document type? 0-1")
    extraction_confidence: float = Field(description="How confident are we in extracted data? 0-1")
    overall: float = Field(description="Overall confidence for this document 0-1")


class DocumentValidationResult(BaseModel):
    """Validation result for a single document"""
    document_id: str = Field(description="Unique document identifier")
    file_name: str = Field(description="Original file name")
    expected_type: DocumentType = Field(description="Expected document type for this slot")
    detected_type: DocumentType = Field(description="Actually detected document type")
    type_match: bool = Field(description="Does detected type match expected?")
    confidence_scores: DocumentConfidenceScores = Field(description="Confidence scores")
    # Make extracted_data optional with default empty dict to handle LLM responses that omit it
    extracted_data: Dict[str, Any] = Field(
        default_factory=dict,
        description="Extracted data from document"
    )
    issues: List[ValidationIssue] = Field(default=[], description="Issues found in this document")


class CrossValidationResult(BaseModel):
    """Result of cross-document validation"""
    validation_type: str = Field(description="Type of cross-validation performed")
    documents_compared: List[str] = Field(description="Document types compared")
    is_consistent: bool = Field(description="Are the values consistent?")
    issue: Optional[ValidationIssue] = Field(default=None, description="Issue if inconsistent")


class EkakshVerificationResult(BaseModel):
    """Complete verification result from Ekaksh"""
    # Metadata
    verification_id: str = Field(description="Unique verification ID")
    timestamp: str = Field(description="Verification timestamp")
    processing_time_ms: int = Field(description="Total processing time in milliseconds")
    
    # Decision
    decision: DecisionStatus = Field(description="Final decision: PASS, NEEDS_CORRECTION, REJECT, MANUAL_REVIEW")
    overall_confidence: float = Field(description="Overall confidence score 0-1")
    
    # Detailed Results
    document_results: List[DocumentValidationResult] = Field(description="Per-document results")
    cross_validation_results: List[CrossValidationResult] = Field(description="Cross-document validation results")
    missing_documents: List[str] = Field(
        default=[],
        description="Required documents that were not provided"
    )
    
    # Issues & Recommendations
    all_issues: List[ValidationIssue] = Field(description="All issues found across documents")
    blocking_issues: List[str] = Field(description="Issue IDs that are blocking")
    
    # Summary for citizen
    summary_en: str = Field(description="Summary message in English")
    summary_mr: str = Field(description="Summary message in Marathi")
    summary_hi: str = Field(description="Summary message in Hindi")
    
    # Audit trail
    models_used: List[str] = Field(description="AI models used in verification")
    reasoning_chain: List[str] = Field(description="Step-by-step reasoning for audit")


# ============================================================================
# CORE EKAKSH ENGINE
# ============================================================================

class EkakshEngine:
    """
    Ekaksh V1 Document Verification Engine
    
    Uses LlamaParse for document parsing and OpenAI for:
    1. Document classification
    2. Data extraction
    3. Validation & cross-checking
    4. Recommendation generation
    """
    
    def __init__(self, llama_api_key: str, openai_api_key: str, openai_model: str = "gpt-4o"):
        self.llama_api_key = llama_api_key
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model
        self.llm = OpenAI(model=openai_model, api_key=openai_api_key)
        
        # Initialize LlamaParse
        # Using auto_mode for optimal balance: automatically upgrades to Premium
        # for complex pages (tables/images) while using Balanced for simpler pages
        self.parser = LlamaParse(
            api_key=llama_api_key,
            auto_mode=True,
            auto_mode_trigger_on_table_in_page=True,  # Upgrade when tables detected
            auto_mode_trigger_on_image_in_page=True,  # Upgrade when images/stamps detected
            vendor_multimodal_model_name='openai-gpt4o',
            high_res_ocr=True,
            result_type="text"
        )
    
    def parse_document(self, pdf_path: str) -> str:
        """Parse PDF document using LlamaParse"""
        file_name = os.path.basename(pdf_path)
        extra_info = {"file_name": file_name}
        
        with open(pdf_path, "rb") as f:
            documents = self.parser.load_data(f, extra_info=extra_info)
        
        return "\n\n".join([doc.text for doc in documents])
    
    def classify_document(self, parsed_text: str) -> DocumentClassification:
        """Classify the document type from parsed text"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DocumentClassification,
            llm=self.llm,
            prompt_template_str="""
            You are an expert document classifier for Indian property transfer documents.
            
            Analyze the following document text and classify it into one of these types:
            - sale_deed: Registered sale agreement/deed (विक्री करारनामा)
            - property_card_7_12: 7/12 extract or property card (सातबारा उतारा)
            - encumbrance_certificate: EC showing property is free from dues (भारमुक्तता प्रमाणपत्र)
            - aadhaar_card: Aadhaar identity card
            - pan_card: PAN card
            - property_tax_receipt: Property tax payment receipt
            - mutation_entry: Mutation/transfer entry record
            - noc_society: Society NOC for property transfer
            - unknown: Cannot determine document type
            
            Also assess:
            - Confidence in classification (0-1)
            - Primary language (English, Marathi, Hindi, Mixed)
            - Whether document is readable
            - Any quality issues (blurry, partial, rotated, etc.)
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text[:8000])  # Limit text length
    
    def extract_sale_deed(self, parsed_text: str) -> SaleDeedExtraction:
        """Extract structured data from sale deed"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=SaleDeedExtraction,
            llm=self.llm,
            prompt_template_str="""
            You are an expert at extracting information from Indian property sale deeds.
            
            Extract the following information from this sale deed document:
            - Buyer/Purchaser name (खरेदीदार)
            - Seller/Vendor name (विक्रेता)
            - Complete property description and address
            - Survey/Gat number if mentioned
            - Sale consideration amount in INR
            - Stamp duty paid
            - Registration date
            - Registration/Document number
            - Sub-registrar office name
            
            Handle both English and Marathi text. If a field is not found, leave it as null.
            Be precise with numerical values - remove commas and convert to numbers.
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text)
    
    def extract_property_card_712(self, parsed_text: str) -> PropertyCard712Extraction:
        """Extract structured data from 7/12 extract"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=PropertyCard712Extraction,
            llm=self.llm,
            prompt_template_str="""
            You are an expert at extracting information from Maharashtra 7/12 extracts (सातबारा उतारा).
            
            Extract the following information:
            - Owner name (मालकाचे नाव / खातेदाराचे नाव)
            - Survey number (गट नंबर / सर्वे नंबर)
            - Hissa number if any
            - Village name (गाव)
            - Taluka (तालुका)
            - District (जिल्हा)
            - Area in hectares (हेक्टर) and convert to square feet if possible
            - Land type (जमिनीचा प्रकार - शेत जमीन / बिगर शेत)
            - Khata number (खाते क्रमांक)
            - Recent mutation entries (फेरफार नोंदी)
            
            Handle Marathi text carefully. Convert area units properly:
            - 1 hectare = 107,639 sq ft
            - 1 acre = 43,560 sq ft
            - 1 guntha = 1,089 sq ft
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text)
    
    def extract_aadhaar(self, parsed_text: str) -> AadhaarExtraction:
        """Extract data from Aadhaar card"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=AadhaarExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Aadhaar card:
            - Full name exactly as printed
            - Aadhaar number (mask middle digits as XXXX-XXXX-1234)
            - Complete address
            - Date of birth
            - Gender
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text)
    
    def extract_pan(self, parsed_text: str) -> PANExtraction:
        """Extract data from PAN card"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=PANExtraction,
            llm=self.llm,
            prompt_template_str="""
            You are an expert at extracting information from Indian PAN (Permanent Account Number) cards issued by the Income Tax Department.
            
            Extract the following information from this PAN card document:
            
            1. **PAN Number**: 
               - Look for a 10-character alphanumeric code (format: ABCPS1234K)
               - Usually appears prominently on the card
               - Extract exactly as shown, including any spaces or hyphens
            
            2. **Name**: 
               - Extract the full name of the cardholder
               - Usually appears in UPPERCASE letters
               - Extract exactly as printed, preserving the exact spelling and format
               - Example: "RAJESH KUMAR SHARMA"
            
            3. **Father's Name**: 
               - Look for text like "Father's Name:", "Father Name:", or "Father:" followed by a name
               - Extract the complete father's name
               - Usually in UPPERCASE
               - Example: "MOHAN LAL SHARMA"
            
            4. **Date of Birth**: 
               - Look for "Date of Birth:", "DOB:", "Birth Date:" followed by a date
               - Common formats: DD/MM/YYYY, DD-MM-YYYY, or DD.MM.YYYY
               - Extract exactly as shown (e.g., "15/03/1985")
            
            **Important Instructions:**
            - Read the entire document text carefully
            - PAN cards may have headers like "INCOME TAX DEPARTMENT", "GOVT. OF INDIA", "Permanent Account Number Card" - ignore these
            - Extract only the actual data values, not labels
            - If a field is not found or unclear, leave it as null
            - Be precise - do not modify or reformat the extracted values
            
            **Example PAN Card Format:**
            INCOME TAX DEPARTMENT
            GOVT. OF INDIA
            Permanent Account Number Card
            ABCPS1234K
            RAJESH KUMAR SHARMA
            Father's Name: MOHAN LAL SHARMA
            Date of Birth: 15/03/1985
            
            From this example, extract:
            - pan_number: "ABCPS1234K"
            - name: "RAJESH KUMAR SHARMA"
            - father_name: "MOHAN LAL SHARMA"
            - dob: "15/03/1985"
            
            Now extract from this actual PAN card document:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text)
    
    def extract_encumbrance_certificate(self, parsed_text: str) -> EncumbranceCertificateExtraction:
        """Extract data from Encumbrance Certificate"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=EncumbranceCertificateExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Encumbrance Certificate (भारमुक्तता प्रमाणपत्र):
            - Property description
            - Issue date of certificate
            - Search period (from and to dates)
            - Encumbrance status (Clear/Has encumbrances)
            - Details of any encumbrances if present
            - Issuing authority
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text)
    
    def validate_and_generate_result(
        self,
        form_data: Dict[str, Any],
        document_extractions: Dict[str, Any],
        document_classifications: Dict[str, DocumentClassification],
        missing_documents: List[str]
    ) -> EkakshVerificationResult:
        """
        Validate all extracted data and generate final verification result
        with confidence scores and recommendations
        """
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=EkakshVerificationResult,
            llm=self.llm,
            prompt_template_str="""
            You are Ekaksh (एकाक्ष), an AI document verification system for Maharashtra property transfers.
            Your task is to validate the submitted documents and form data, identify issues, and provide recommendations.
            
            ## Form Data Submitted by Applicant:
            {form_data}
            
            ## Extracted Data from Documents:
            {document_extractions}
            
            ## Document Classifications:
            {document_classifications}
            
            ## Missing / Not Uploaded Documents:
            {missing_documents}
            
            ## Validation Rules to Apply:
            
            1. **Name Consistency (CRITICAL)**
               - Applicant name in form must match Aadhaar name (allow minor variations like initials)
               - Applicant name should match PAN name (PAN is usually UPPERCASE)
               - Seller name in form must match owner name in 7/12 extract
            
            2. **Document Type Verification (CRITICAL)**
               - Each uploaded document must match its expected type
               - If wrong document uploaded, flag immediately
               - If a required document is missing entirely, create a CRITICAL issue for it
            
            3. **Property Details Match (HIGH)**
               - Property area in form should match 7/12 (allow 5% tolerance)
               - Property address/survey number should be consistent across documents
            
            4. **Transaction Amount Match (HIGH)**
               - Amount in form must match sale deed consideration
            
            5. **Document Validity (MEDIUM)**
               - Encumbrance certificate should be recent (within 30 days ideally)
            
            6. **Seller-Owner Chain (CRITICAL)**
               - Seller in sale deed must be current owner in 7/12
            
            ## Your Response Must Include:
            
            1. **Decision**: 
               - PASS: All critical checks pass, confidence > 0.85
               - NEEDS_CORRECTION: Issues found but fixable by citizen
               - REJECT: Fundamental problems requiring new documents
               - MANUAL_REVIEW: Edge cases requiring human judgment
            
            2. **Confidence Scores** (0-1 scale):
               - Per document: quality, relevance, extraction confidence
               - Overall confidence
            
            3. **Issues Found**:
               - Each issue with severity, description
               - Specific recommendations in **all three languages**:
                 - English (clear and concise)
               
            
            4. **Summary Messages** in all three languages (high‑quality Marathi and Hindi, not transliterated English)
            
            5. **Missing Documents List**:
               - Populate the `missing_documents` field with all required document types that were not provided
            
            6. **Reasoning Chain**: Step-by-step audit trail
            
            Generate a unique verification_id using format: EKA-{timestamp}-{random}
            Current timestamp: {timestamp}
            """
        )
        
        timestamp = datetime.now().isoformat()
        
        result = program(
            form_data=json.dumps(form_data, indent=2, ensure_ascii=False),
            document_extractions=json.dumps(document_extractions, indent=2, ensure_ascii=False),
            document_classifications=json.dumps(
                {k: v.model_dump() for k, v in document_classifications.items()}, 
                indent=2
            ),
            missing_documents=json.dumps(missing_documents, indent=2),
            timestamp=timestamp
        )
        
        return result
    
    def verify_property_transfer(
        self,
        form_data: Dict[str, Any],
        documents: Dict[str, str]  # {doc_type: file_path}
    ) -> EkakshVerificationResult:
        """
        Main verification method - processes all documents and returns result
        
        Args:
            form_data: Form data submitted by applicant
            documents: Dictionary mapping document types to file paths
            
        Returns:
            EkakshVerificationResult with complete verification details
        """
        import time
        start_time = time.time()
        
        # Determine which required documents are missing
        required_docs = {
            "sale_deed",
            "property_card_7_12",
            "aadhaar_card",
            "pan_card",
        }
        provided_docs = set(documents.keys())
        missing_documents = sorted(list(required_docs - provided_docs))
        
        document_extractions = {}
        document_classifications = {}
        
        # Process each document
        for doc_type, file_path in documents.items():
            print(f"Processing: {doc_type} - {file_path}")
            
            # Parse document
            parsed_text = self.parse_document(file_path)
            
            # Classify document
            print('parsed_data: ',parsed_text)
            classification = self.classify_document(parsed_text)
            document_classifications[doc_type] = classification
            
            # Extract data based on detected type
            if classification.detected_type == DocumentType.SALE_DEED:
                extraction = self.extract_sale_deed(parsed_text)
            elif classification.detected_type == DocumentType.PROPERTY_CARD_7_12:
                extraction = self.extract_property_card_712(parsed_text)
            elif classification.detected_type == DocumentType.AADHAAR_CARD:
                extraction = self.extract_aadhaar(parsed_text)
            elif classification.detected_type == DocumentType.PAN_CARD:
                extraction = self.extract_pan(parsed_text)
            elif classification.detected_type == DocumentType.ENCUMBRANCE_CERTIFICATE:
                extraction = self.extract_encumbrance_certificate(parsed_text)
            else:
                extraction = {"raw_text": parsed_text[:2000], "note": "Unknown document type"}
            
            if hasattr(extraction, 'model_dump'):
                document_extractions[doc_type] = extraction.model_dump()
            else:
                document_extractions[doc_type] = extraction
        
        # Validate and generate result
        result = self.validate_and_generate_result(
            form_data=form_data,
            document_extractions=document_extractions,
            document_classifications=document_classifications,
            missing_documents=missing_documents
        )
        
        # Update processing time
        result.processing_time_ms = int((time.time() - start_time) * 1000)
        result.models_used = ["llama-parse", self.openai_model]
        
        return result


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def save_result_json(result: EkakshVerificationResult, output_path: str):
    """
    Save verification result as JSON, appending to existing results.
    Previous results are preserved and organized by verification_id.
    """
    result_data = result.model_dump()
    verification_id = result.verification_id
    
    # Load existing results if file exists
    existing_results = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
                # Handle both dict format (keyed by ID) and list format (legacy)
                if isinstance(existing_data, dict):
                    existing_results = existing_data
                elif isinstance(existing_data, list):
                    # Convert legacy list format to dict format
                    for item in existing_data:
                        if isinstance(item, dict) and 'verification_id' in item:
                            existing_results[item['verification_id']] = item
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not read existing results file: {e}. Starting fresh.")
            existing_results = {}
    
    # Add or update the new result (keyed by verification_id)
    existing_results[verification_id] = result_data
    
    # Save all results back to file
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(existing_results, f, indent=2, ensure_ascii=False)
    
    # print(f"Result saved with verification_id: {verification_id}")
    # print(f"Total results in file: {len(existing_results)}")


def load_result_json(verification_id: str, output_path: str) -> Optional[Dict[str, Any]]:
    """
    Load a specific verification result by verification_id from the JSON file.
    
    Args:
        verification_id: The verification ID to retrieve
        output_path: Path to the JSON file containing results
        
    Returns:
        The result dictionary if found, None otherwise
    """
    if not os.path.exists(output_path):
        return None
    
    try:
        with open(output_path, 'r', encoding='utf-8') as f:
            existing_data = json.load(f)
            # Handle both dict format (keyed by ID) and list format (legacy)
            if isinstance(existing_data, dict):
                return existing_data.get(verification_id)
            elif isinstance(existing_data, list):
                # Search in legacy list format
                for item in existing_data:
                    if isinstance(item, dict) and item.get('verification_id') == verification_id:
                        return item
    except (json.JSONDecodeError, IOError) as e:
        print(f"Error reading results file: {e}")
        return None
    
    return None


def load_all_results_json(output_path: str) -> Dict[str, Dict[str, Any]]:
    """
    Load all verification results from the JSON file.
    
    Args:
        output_path: Path to the JSON file containing results
        
    Returns:
        Dictionary keyed by verification_id containing all results
    """
    if not os.path.exists(output_path):
        return {}
    
    try:
        with open(output_path, 'r', encoding='utf-8') as f:
            existing_data = json.load(f)
            # Handle both dict format (keyed by ID) and list format (legacy)
            if isinstance(existing_data, dict):
                return existing_data
            elif isinstance(existing_data, list):
                # Convert legacy list format to dict format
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
    """Print a human-readable summary of verification result"""
    print("\n" + "="*70)
    print(f"EKAKSH VERIFICATION RESULT")
    print("="*70)
    print(f"Verification ID: {result.verification_id}")
    print(f"Timestamp: {result.timestamp}")
    print(f"Processing Time: {result.processing_time_ms}ms")
    print("-"*70)
    print(f"DECISION: {result.decision.value}")
    print(f"CONFIDENCE: {result.overall_confidence:.2%}")
    print("-"*70)
    
    # Show missing documents, if any
    if result.missing_documents:
        print("\nMISSING DOCUMENTS:")
        for doc in result.missing_documents:
            print(f"  - {doc}")
        print("-"*70)
    
    # Per-document summary
    if result.document_results:
        print("\nDOCUMENT RESULTS:")
        for doc in result.document_results:
            print(f"  - {doc.document_id} ({doc.file_name})")
            print(f"    expected: {doc.expected_type.value}, detected: {doc.detected_type.value}, type_match: {doc.type_match}")
            print(
                f"    doc_quality: {doc.confidence_scores.document_quality:.2f}, "
                f"relevance: {doc.confidence_scores.document_relevance:.2f}, "
                f"extraction_conf: {doc.confidence_scores.extraction_confidence:.2f}, "
                f"overall: {doc.confidence_scores.overall:.2f}"
            )
        print("-"*70)
    
    if result.all_issues:
        print(f"\nISSUES FOUND ({len(result.all_issues)}):")
        for issue in result.all_issues:
            print(f"  [{issue.severity.value}] {issue.issue_type}")
            print(f"    → {issue.description}")
            print(f"    → Recommendation (EN): {issue.recommendation_en}")
    else:
        print("\n✓ No issues found")
    
    print("-"*70)
    print("SUMMARY:")
    print(f"  English: {result.summary_en}")
    print(f"  Marathi: {result.summary_mr}")
    print(f"  Hindi:   {result.summary_hi}")
    print("="*70 + "\n")


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == "__main__":
    # Load variables from .env into the environment (development convenience)
    load_dotenv()

    # Configuration
    LLAMA_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    
    # Basic sanity checks for required API keys
    if not LLAMA_API_KEY:
        raise RuntimeError(
            "Missing LlamaParse API key. Please set the 'LLAMA_CLOUD_API_KEY' "
            "environment variable before running ekaksh_engine.py."
        )
    if not OPENAI_API_KEY:
        raise RuntimeError(
            "Missing OpenAI API key. Please set the 'OPENAI_API_KEY' "
            "environment variable before running ekaksh_engine.py."
        )
    
    # Initialize engine
    engine = EkakshEngine(
        llama_api_key=LLAMA_API_KEY,
        openai_api_key=OPENAI_API_KEY,
        openai_model="gpt-4o"
    )
    
    # Example form data
    form_data = {
        "applicant_name": "Rajesh Kumar Sharma",
        "father_name": " MOHAN LAL SHARMA",
        "applicant_address": "Flat 302, Sai Heights, Kothrud, Pune 411038",
        "contact_number": "6265827287",
        "email": "rajesh.sharma@gmail.com",
        "property_address": "Plot No. 45, Survey No. 123/4, Village Baner, Taluka Haveli, District Pune",
        "property_type": "Residential Plot",
        "property_area_sqft": 1200,
        "seller_name": "Suresh Pandurang Patil",
        "transaction_amount": 7500000,
        "transaction_date": "2024-01-15"
    }
    
    # Example documents (paths to uploaded files)
    documents = {
       "doc":r"C:\Users\91626\Desktop\property rejcted app\property rejcted app\TU000364\_02-06-2025-11-49-53_asim gulam rasil khan seel deed.pdf"
    }
    
    # Run verification
    result = engine.verify_property_transfer(form_data, documents)
    print_result_summary(result)
    save_result_json(result, "verification_result.json")
    
    # print("Ekaksh V1 Engine initialized successfully!")
    # print("Use engine.verify_property_transfer(form_data, documents) to verify submissions.")
