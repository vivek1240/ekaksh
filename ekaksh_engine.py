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

Author: Vivek Singh
Version: 3.0
"""

import os
import json
import uuid
import base64
from types import SimpleNamespace
from typing import List, Optional, Dict, Any, Tuple, Union
from datetime import datetime, timedelta
from pathlib import Path
from enum import Enum
import re
from difflib import SequenceMatcher

from pydantic import BaseModel, Field, ValidationError
from llama_parse import LlamaParse
from llama_index.llms.openai import OpenAI
from llama_index.program.openai import OpenAIPydanticProgram
from dotenv import load_dotenv

# Optional: For image preprocessing (improves OCR quality)
try:
    from PIL import Image, ImageEnhance, ImageFilter
    import io
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    print("⚠️ PIL/Pillow not installed - image preprocessing disabled")
    print("   Install with: pip install Pillow")


# ============================================================================
# ENUMS & CONSTANTS
# ============================================================================

# Supported file extensions
SUPPORTED_PDF_EXTENSIONS = {'.pdf'}
SUPPORTED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp', '.gif', '.webp'}
SUPPORTED_EXTENSIONS = SUPPORTED_PDF_EXTENSIONS | SUPPORTED_IMAGE_EXTENSIONS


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


class ConsistencyCheckType(str, Enum):
    """Types of cross-document consistency checks"""
    NAME_MATCH = "name_match"
    ADDRESS_MATCH = "address_match"
    PROPERTY_DETAILS = "property_details"
    BUYER_SELLER_CHAIN = "buyer_seller_chain"
    DATE_SEQUENCE = "date_sequence"
    AMOUNT_CONSISTENCY = "amount_consistency"
    SEAL_VERIFICATION = "seal_verification"
    SIGNATURE_PRESENCE = "signature_presence"
    SURVEY_NUMBER_MATCH = "survey_number_match"


class DocumentType(str, Enum):
    """Comprehensive document type enumeration"""
    # Identity Documents
    AADHAAR_CARD = "aadhaar_card"
    PAN_CARD = "pan_card"
    VOTER_ID = "voter_id"
    PASSPORT = "passport"
    DRIVING_LICENSE = "driving_license"
    
    # Property Documents
    SALE_DEED = "sale_deed"
    GIFT_DEED = "gift_deed"
    PARTITION_DEED = "partition_deed"
    LEASE_DEED = "lease_deed"
    MORTGAGE_DEED = "mortgage_deed"
    PROPERTY_CARD_7_12 = "property_card_7_12"
    ENCUMBRANCE_CERTIFICATE = "encumbrance_certificate"
    PROPERTY_TAX_RECEIPT = "property_tax_receipt"
    MUTATION_ENTRY = "mutation_entry"
    KHATA_CERTIFICATE = "khata_certificate"
    CONVERSION_ORDER = "conversion_order"
    APPROVED_PLAN = "approved_plan"
    COMPLETION_CERTIFICATE = "completion_certificate"
    OCCUPANCY_CERTIFICATE = "occupancy_certificate"
    
    # NOCs and Certificates
    NOC_SOCIETY = "noc_society"
    NOC_BANK = "noc_bank"
    NOC_MUNICIPAL = "noc_municipal"
    CLEARANCE_CERTIFICATE = "clearance_certificate"
    
    # Financial Documents
    BANK_STATEMENT = "bank_statement"
    ITR_FORM = "itr_form"
    FORM_16 = "form_16"
    
    # Legal Documents
    POWER_OF_ATTORNEY = "power_of_attorney"
    AFFIDAVIT = "affidavit"
    COURT_ORDER = "court_order"
    WILL_TESTAMENT = "will_testament"
    SUCCESSION_CERTIFICATE = "succession_certificate"
    LEGAL_HEIR_CERTIFICATE = "legal_heir_certificate"
    
    # Utility & Other
    UTILITY_BILL = "utility_bill"
    PHOTOGRAPH = "photograph"
    UNKNOWN = "unknown"


# Required documents for different transaction types
REQUIRED_DOCS_PROPERTY_TRANSFER = {
    "critical": [
        DocumentType.SALE_DEED,
        DocumentType.AADHAAR_CARD,
        DocumentType.PAN_CARD,
    ],
    "important": [
        DocumentType.PROPERTY_CARD_7_12,
        DocumentType.ENCUMBRANCE_CERTIFICATE,
    ],
    "recommended": [
        DocumentType.PROPERTY_TAX_RECEIPT,
        DocumentType.NOC_SOCIETY,
        DocumentType.MUTATION_ENTRY,
    ]
}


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


class VoterIDExtraction(BaseModel):
    """Extracted data from Voter ID Card"""
    name: Optional[str] = Field(default=None, description="Full name as on Voter ID")
    voter_id_number: Optional[str] = Field(default=None, description="EPIC number")
    father_husband_name: Optional[str] = Field(default=None, description="Father's/Husband's name")
    address: Optional[str] = Field(default=None, description="Address on Voter ID")
    dob: Optional[str] = Field(default=None, description="Date of birth")
    gender: Optional[str] = Field(default=None, description="Gender")
    constituency: Optional[str] = Field(default=None, description="Assembly/Parliamentary constituency")


class DrivingLicenseExtraction(BaseModel):
    """Extracted data from Driving License"""
    name: Optional[str] = Field(default=None, description="Full name")
    license_number: Optional[str] = Field(default=None, description="License number")
    address: Optional[str] = Field(default=None, description="Address")
    dob: Optional[str] = Field(default=None, description="Date of birth")
    issue_date: Optional[str] = Field(default=None, description="Date of issue")
    validity_date: Optional[str] = Field(default=None, description="Valid till date")
    vehicle_classes: Optional[List[str]] = Field(default=None, description="Vehicle classes authorized")
    issuing_authority: Optional[str] = Field(default=None, description="RTO/Issuing authority")


class PassportExtraction(BaseModel):
    """Extracted data from Passport"""
    name: Optional[str] = Field(default=None, description="Full name")
    passport_number: Optional[str] = Field(default=None, description="Passport number")
    nationality: Optional[str] = Field(default=None, description="Nationality")
    dob: Optional[str] = Field(default=None, description="Date of birth")
    place_of_birth: Optional[str] = Field(default=None, description="Place of birth")
    issue_date: Optional[str] = Field(default=None, description="Date of issue")
    expiry_date: Optional[str] = Field(default=None, description="Date of expiry")
    place_of_issue: Optional[str] = Field(default=None, description="Place of issue")
    father_name: Optional[str] = Field(default=None, description="Father's name")
    mother_name: Optional[str] = Field(default=None, description="Mother's name")
    address: Optional[str] = Field(default=None, description="Address")


class PowerOfAttorneyExtraction(BaseModel):
    """Extracted data from Power of Attorney"""
    principal_name: Optional[str] = Field(default=None, description="Name of principal (grantor)")
    attorney_name: Optional[str] = Field(default=None, description="Name of attorney (agent)")
    execution_date: Optional[str] = Field(default=None, description="Date of execution")
    registration_date: Optional[str] = Field(default=None, description="Registration date if registered")
    registration_number: Optional[str] = Field(default=None, description="Registration number")
    powers_granted: Optional[List[str]] = Field(default=None, description="List of powers granted")
    property_description: Optional[str] = Field(default=None, description="Property description if property-specific POA")
    validity_period: Optional[str] = Field(default=None, description="Validity period if specified")
    is_registered: bool = Field(default=False, description="Whether POA is registered")
    witnesses: Optional[List[str]] = Field(default=None, description="Names of witnesses")


class PropertyTaxReceiptExtraction(BaseModel):
    """Extracted data from Property Tax Receipt"""
    owner_name: Optional[str] = Field(default=None, description="Owner name as per records")
    property_id: Optional[str] = Field(default=None, description="Property ID/Assessment number")
    property_address: Optional[str] = Field(default=None, description="Property address")
    tax_period: Optional[str] = Field(default=None, description="Tax period (year/quarter)")
    tax_amount: Optional[float] = Field(default=None, description="Tax amount paid")
    payment_date: Optional[str] = Field(default=None, description="Payment date")
    receipt_number: Optional[str] = Field(default=None, description="Receipt number")
    municipal_authority: Optional[str] = Field(default=None, description="Municipal corporation/council name")
    arrears: Optional[float] = Field(default=None, description="Arrears if any")


class NOCExtraction(BaseModel):
    """Extracted data from No Objection Certificate"""
    issuing_authority: Optional[str] = Field(default=None, description="Authority issuing NOC")
    noc_type: Optional[str] = Field(default=None, description="Type of NOC (society, bank, municipal, etc.)")
    applicant_name: Optional[str] = Field(default=None, description="Name of applicant")
    property_description: Optional[str] = Field(default=None, description="Property description")
    issue_date: Optional[str] = Field(default=None, description="Date of issue")
    reference_number: Optional[str] = Field(default=None, description="Reference/Certificate number")
    validity_date: Optional[str] = Field(default=None, description="Validity date if applicable")
    purpose: Optional[str] = Field(default=None, description="Purpose for which NOC is issued")
    conditions: Optional[List[str]] = Field(default=None, description="Any conditions attached")


class MutationEntryExtraction(BaseModel):
    """Extracted data from Mutation Entry/Ferfar"""
    entry_number: Optional[str] = Field(default=None, description="Mutation/Ferfar entry number")
    entry_date: Optional[str] = Field(default=None, description="Date of entry")
    previous_owner: Optional[str] = Field(default=None, description="Previous owner name")
    new_owner: Optional[str] = Field(default=None, description="New owner name")
    property_description: Optional[str] = Field(default=None, description="Property description")
    survey_number: Optional[str] = Field(default=None, description="Survey number")
    cause_of_mutation: Optional[str] = Field(default=None, description="Reason for mutation (sale, gift, inheritance, etc.)")
    document_reference: Optional[str] = Field(default=None, description="Reference to supporting document")
    status: Optional[str] = Field(default=None, description="Status (approved, pending, etc.)")


class GenericDocumentExtraction(BaseModel):
    """Generic extraction for unknown or other document types"""
    document_title: Optional[str] = Field(default=None, description="Title or heading of document")
    issuing_authority: Optional[str] = Field(default=None, description="Authority that issued the document")
    issue_date: Optional[str] = Field(default=None, description="Date of issue")
    reference_number: Optional[str] = Field(default=None, description="Any reference/serial number")
    primary_person_name: Optional[str] = Field(default=None, description="Main person named in document")
    secondary_person_names: Optional[List[str]] = Field(default=None, description="Other persons mentioned")
    property_details: Optional[str] = Field(default=None, description="Property details if mentioned")
    key_information: Optional[Dict[str, str]] = Field(default=None, description="Key-value pairs of important information")
    has_seal: bool = Field(default=False, description="Whether official seal is present")
    has_signature: bool = Field(default=False, description="Whether signature is present")


class DocumentClassification(BaseModel):
    """Classification result for uploaded document"""
    detected_type: DocumentType = Field(description="Detected document type")
    confidence: float = Field(description="Classification confidence 0-1")
    language_detected: Optional[str] = Field(default=None, description="Primary language in document")
    is_readable: bool = Field(default=True, description="Whether document is readable")
    quality_issues: Optional[List[str]] = Field(default=None, description="Any quality issues detected")


class LanguageDetection(BaseModel):
    """Language detection result"""
    language: str = Field(description="Detected language code (e.g., 'en', 'mr', 'hi', 'ta', 'te')")
    language_name: str = Field(description="Full language name (e.g., 'English', 'Marathi', 'Hindi')")
    confidence: float = Field(description="Confidence score 0-1")
    needs_translation: bool = Field(description="Whether translation to English is needed")


class DocumentEntity(BaseModel):
    """Entity (person/organization) detected in document"""
    entity_type: str = Field(description="Type: 'person', 'organization', 'property'")
    name: str = Field(description="Name of the entity")
    role: Optional[str] = Field(default=None, description="Role: 'buyer', 'seller', 'owner', 'applicant', etc.")
    confidence: float = Field(description="Confidence score 0-1")


class DocumentEntitiesList(BaseModel):
    """List of entities detected in a document"""
    entities: List[DocumentEntity] = Field(description="List of entities found in the document")


class DocumentBoundary(BaseModel):
    """Boundary information for a document segment"""
    start_page: int = Field(description="Starting page number")
    end_page: int = Field(description="Ending page number")
    start_char_index: Optional[int] = Field(default=None, description="Character index where document starts")
    end_char_index: Optional[int] = Field(default=None, description="Character index where document ends")
    detected_type: DocumentType = Field(description="Detected document type")
    confidence: float = Field(description="Confidence in boundary detection 0-1")
    key_indicators: List[str] = Field(default=[], description="Key phrases/indicators that identify this document")
    estimated_pages: int = Field(default=1, description="Estimated number of pages for this document type")


class DocumentBoundaries(BaseModel):
    """Detected document boundaries in parsed text"""
    boundaries: List[DocumentBoundary] = Field(description="List of detected document boundaries")
    total_segments: int = Field(description="Total number of document segments found")
    coverage_pages: int = Field(description="Total pages covered by detected boundaries")
    notes: str = Field(description="Notes about boundary detection")


class DocumentPresenceAnalysis(BaseModel):
    """Analysis of which documents are present and relevant"""
    documents_present: List[str] = Field(description="List of document types that were detected")
    documents_relevant: List[str] = Field(description="List of document types relevant for property transfer verification")
    documents_missing: List[str] = Field(description="List of critical documents that are missing")
    documents_irrelevant: List[str] = Field(description="List of documents that are not relevant for property transfer")
    analysis_notes: str = Field(description="Notes about document presence and relevance")


class DocumentPresenceDetail(BaseModel):
    """Detailed presence information for each document"""
    document_type: str = Field(description="Type of document")
    is_present: bool = Field(description="Whether document is present")
    confidence: float = Field(description="Confidence score 0-1 for detection")
    file_source: Optional[str] = Field(default=None, description="Source file path")
    page_numbers: Optional[List[int]] = Field(default=None, description="Page numbers in source file")
    quality_score: float = Field(default=0.0, description="Quality score of the document 0-1")
    issues: List[str] = Field(default=[], description="Issues with this document")


class ConsistencyCheckResult(BaseModel):
    """Result of a single consistency check between documents"""
    check_type: str = Field(description="Type of consistency check performed")
    documents_involved: List[str] = Field(description="Document types involved in this check")
    field_name: str = Field(description="Field being compared")
    values_compared: Dict[str, str] = Field(description="Values from each document")
    is_consistent: bool = Field(description="Whether values are consistent")
    similarity_score: float = Field(description="Similarity score 0-1")
    issue_description: Optional[str] = Field(default=None, description="Description of inconsistency if any")
    severity: Optional[IssueSeverity] = Field(default=None, description="Severity if inconsistent")


class PersonProfile(BaseModel):
    """Aggregated profile of a person across all documents"""
    role: str = Field(description="Role: buyer, seller, owner, applicant")
    names_found: Dict[str, str] = Field(description="Names found in each document type")
    canonical_name: str = Field(description="Best determined canonical name")
    name_consistency_score: float = Field(description="How consistent names are across documents 0-1")
    id_documents: Dict[str, str] = Field(description="ID document numbers (Aadhaar, PAN, etc.)")
    addresses_found: Dict[str, str] = Field(description="Addresses found in documents")
    address_consistency_score: float = Field(description="How consistent addresses are 0-1")


class SealSignatureAnalysis(BaseModel):
    """Analysis of seals and signatures in documents"""
    document_type: str = Field(description="Document type analyzed")
    has_official_seal: bool = Field(description="Whether official seal is detected")
    seal_quality: Optional[str] = Field(default=None, description="Seal quality: clear, partial, unclear")
    has_signature: bool = Field(description="Whether signature is detected")
    signature_count: int = Field(default=0, description="Number of signatures detected")
    expected_seals: List[str] = Field(default=[], description="Expected seals for this document type")
    missing_seals: List[str] = Field(default=[], description="Missing expected seals")
    verification_notes: str = Field(description="Notes about seal/signature verification")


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
    total_documents_processed: int = Field(default=0, description="Total number of documents processed")
    total_files_processed: int = Field(default=0, description="Total number of input files processed")
    
    # Decision
    decision: DecisionStatus = Field(description="Final decision: PASS, NEEDS_CORRECTION, REJECT, MANUAL_REVIEW")
    overall_confidence: float = Field(description="Overall confidence score 0-1")
    
    # Document Presence Summary
    documents_present: List[str] = Field(default=[], description="List of document types that are present")
    documents_missing_critical: List[str] = Field(default=[], description="Critical documents that are missing")
    documents_missing_important: List[str] = Field(default=[], description="Important documents that are missing")
    documents_missing_recommended: List[str] = Field(default=[], description="Recommended documents that are missing")
    document_presence_details: List[Dict[str, Any]] = Field(default=[], description="Detailed presence info per document type")
    
    # Detailed Results
    document_results: List[DocumentValidationResult] = Field(description="Per-document results")
    cross_validation_results: List[CrossValidationResult] = Field(description="Cross-document validation results")
    missing_documents: List[str] = Field(
        default=[],
        description="Required documents that were not provided"
    )
    
    # Consistency Analysis
    consistency_checks: List[Dict[str, Any]] = Field(default=[], description="Results of all consistency checks")
    name_consistency_score: float = Field(default=0.0, description="Overall name consistency across documents 0-1")
    property_consistency_score: float = Field(default=0.0, description="Property details consistency 0-1")
    person_profiles: List[Dict[str, Any]] = Field(default=[], description="Aggregated person profiles from documents")
    
    # Seal & Signature Analysis
    seal_signature_analysis: List[Dict[str, Any]] = Field(default=[], description="Seal and signature verification results")
    
    # Issues & Recommendations
    all_issues: List[ValidationIssue] = Field(description="All issues found across documents")
    blocking_issues: List[str] = Field(description="Issue IDs that are blocking")
    issues_by_severity: Dict[str, int] = Field(default={}, description="Count of issues by severity level")
    
    # Summary for citizen
    summary_en: str = Field(description="Summary message in English")
    summary_mr: str = Field(description="Summary message in Marathi")
    summary_hi: str = Field(description="Summary message in Hindi")
    
    # What's Good / What's Missing / What's Wrong
    whats_good: List[str] = Field(default=[], description="List of things that passed verification")
    whats_missing: List[str] = Field(default=[], description="List of missing documents/information")
    whats_wrong: List[str] = Field(default=[], description="List of issues/inconsistencies found")
    
    # Audit trail
    models_used: List[str] = Field(description="AI models used in verification")
    reasoning_chain: List[str] = Field(description="Step-by-step reasoning for audit")


# ============================================================================
# HELPER FUNCTIONS - IMAGE PREPROCESSING FOR BETTER OCR
# ============================================================================

def preprocess_image_for_ocr(image_path: str, output_path: Optional[str] = None) -> str:
    """
    Preprocess image to improve OCR quality for poor/scanned documents.
    
    Applies:
    - Grayscale conversion
    - Contrast enhancement
    - Sharpening
    - Noise reduction
    
    Args:
        image_path: Path to input image
        output_path: Optional path to save preprocessed image
        
    Returns:
        Path to preprocessed image (temp file if output_path not provided)
    """
    if not PIL_AVAILABLE:
        return image_path  # Return original if PIL not available
    
    try:
        # Open image
        img = Image.open(image_path)
        
        # Convert to RGB if needed
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        # 1. Convert to grayscale (improves OCR)
        img = img.convert('L')
        
        # 2. Increase contrast
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.5)  # 50% more contrast
        
        # 3. Increase sharpness
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(2.0)  # 2x sharpness
        
        # 4. Denoise
        img = img.filter(ImageFilter.MedianFilter(size=3))
        
        # 5. Increase brightness slightly
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(1.1)
        
        # Save preprocessed image
        if output_path is None:
            # Create temp file
            import tempfile
            fd, output_path = tempfile.mkstemp(suffix='.png')
            os.close(fd)
        
        img.save(output_path, 'PNG', quality=100, optimize=False)
        
        return output_path
        
    except Exception as e:
        print(f"⚠️ Image preprocessing failed: {e}")
        return image_path  # Return original on error


# ============================================================================
# HELPER FUNCTIONS - FILE TYPE & NAME MATCHING
# ============================================================================

def get_file_type(file_path: str) -> str:
    """
    Determine file type from extension.
    Returns: 'pdf', 'image', or 'unsupported'
    """
    ext = Path(file_path).suffix.lower()
    if ext in SUPPORTED_PDF_EXTENSIONS:
        return 'pdf'
    elif ext in SUPPORTED_IMAGE_EXTENSIONS:
        return 'image'
    else:
        return 'unsupported'


def normalize_name(name: str) -> str:
    """
    Normalize a name for comparison.
    - Lowercase
    - Remove extra spaces
    - Remove common titles (Mr., Mrs., Shri, Smt., etc.)
    """
    if not name:
        return ""
    
    # Lowercase and strip
    name = name.lower().strip()
    
    # Remove common titles
    titles = [
        r'\bmr\.?\s*', r'\bmrs\.?\s*', r'\bms\.?\s*', r'\bmiss\.?\s*',
        r'\bshri\.?\s*', r'\bsmt\.?\s*', r'\bkumari\.?\s*', r'\bkum\.?\s*',
        r'\bdr\.?\s*', r'\bprof\.?\s*', r'\bsir\.?\s*', r'\blate\.?\s*',
        r'\bs/o\.?\s*', r'\bd/o\.?\s*', r'\bw/o\.?\s*', r'\bc/o\.?\s*',
    ]
    
    for title in titles:
        name = re.sub(title, '', name, flags=re.IGNORECASE)
    
    # Remove extra whitespace
    name = ' '.join(name.split())
    
    return name


def calculate_name_similarity(name1: str, name2: str) -> float:
    """
    Calculate similarity between two names.
    Returns a score between 0 and 1.
    """
    if not name1 or not name2:
        return 0.0
    
    # Normalize names
    n1 = normalize_name(name1)
    n2 = normalize_name(name2)
    
    if not n1 or not n2:
        return 0.0
    
    # Exact match after normalization
    if n1 == n2:
        return 1.0
    
    # Use SequenceMatcher for similarity
    base_similarity = SequenceMatcher(None, n1, n2).ratio()
    
    # Also check if one is substring of other (for abbreviated names)
    if n1 in n2 or n2 in n1:
        base_similarity = max(base_similarity, 0.85)
    
    # Check word-level matching (handles middle name variations)
    words1 = set(n1.split())
    words2 = set(n2.split())
    
    if words1 and words2:
        common_words = words1 & words2
        word_similarity = len(common_words) / max(len(words1), len(words2))
        base_similarity = max(base_similarity, word_similarity)
    
    return base_similarity


def calculate_address_similarity(addr1: str, addr2: str) -> float:
    """
    Calculate similarity between two addresses.
    Returns a score between 0 and 1.
    """
    if not addr1 or not addr2:
        return 0.0
    
    # Normalize addresses
    a1 = addr1.lower().strip()
    a2 = addr2.lower().strip()
    
    # Remove common noise words
    noise_words = ['flat', 'no', 'no.', 'room', 'floor', 'wing', 'building', 'bldg', 
                   'road', 'rd', 'street', 'st', 'lane', 'near', 'opp', 'opposite']
    
    for word in noise_words:
        a1 = re.sub(rf'\b{word}\.?\s*', '', a1)
        a2 = re.sub(rf'\b{word}\.?\s*', '', a2)
    
    a1 = ' '.join(a1.split())
    a2 = ' '.join(a2.split())
    
    return SequenceMatcher(None, a1, a2).ratio()


def extract_numeric_part(text: str) -> str:
    """Extract numeric/alphanumeric identifier from text"""
    if not text:
        return ""
    # Extract numbers and common ID patterns
    matches = re.findall(r'[\dA-Z]+[-/]?[\dA-Z]*', text.upper())
    return ''.join(matches)


def reclassify_by_patterns(text: str, current_classification: DocumentType) -> Tuple[DocumentType, float]:
    """
    Try to reclassify UNKNOWN documents using pattern matching.
    Returns: (document_type, confidence_boost)
    """
    if not text:
        return current_classification, 0.0
    
    text_upper = text.upper()
    text_lower = text.lower()
    
    # PAN Card patterns - very strong indicators
    pan_indicators = [
        'INCOME TAX DEPARTMENT',
        'INCOME TAX DEPARTMEN',  # OCR truncation
        'PERMANENT ACCOUNT NUMBER',
        'GOVT. OF INDIA',
        'INCOME TAX',
    ]
    # PAN number pattern: 5 letters + 4 digits + 1 letter (e.g., ABCDE1234F); also match when spaces present
    pan_number_pattern = r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'
    text_no_spaces = re.sub(r'\s+', '', text_upper)
    has_pan_number = bool(re.search(pan_number_pattern, text_upper)) or bool(re.search(r'[A-Z]{5}[0-9]{4}[A-Z]', text_no_spaces))
    
    if any(indicator in text_upper for indicator in pan_indicators) or has_pan_number:
        # Strong PAN card indicators
        score = 0.0
        if 'INCOME TAX' in text_upper:
            score += 0.4
        if 'PERMANENT ACCOUNT NUMBER' in text_upper:
            score += 0.4
        if has_pan_number:
            score += 0.3
        return DocumentType.PAN_CARD, min(score, 0.9)
    
    # Aadhaar Card patterns
    aadhaar_indicators = ['UIDAI', 'आधार', 'AADHAAR', 'UNIQUE IDENTIFICATION']
    # Aadhaar number pattern: 12 digits
    aadhaar_number_pattern = r'\b\d{4}\s?\d{4}\s?\d{4}\b'
    
    if any(indicator in text_upper for indicator in aadhaar_indicators) or re.search(aadhaar_number_pattern, text):
        score = 0.0
        if 'UIDAI' in text_upper or 'UNIQUE IDENTIFICATION' in text_upper:
            score += 0.5
        if re.search(aadhaar_number_pattern, text):
            score += 0.3
        return DocumentType.AADHAAR_CARD, min(score, 0.9)
    
    # Voter ID patterns
    voter_indicators = ['ELECTION COMMISSION', 'EPIC', 'ELECTOR']
    if any(indicator in text_upper for indicator in voter_indicators):
        return DocumentType.VOTER_ID, 0.7
    
    # Passport patterns
    passport_indicators = ['PASSPORT', 'REPUBLIC OF INDIA', 'NATIONALITY']
    if any(indicator in text_upper for indicator in passport_indicators):
        return DocumentType.PASSPORT, 0.7
    
    # Sale Deed patterns
    sale_deed_indicators = ['SALE DEED', 'विक्री', 'करारनामा', 'SUB-REGISTRAR', 'CONSIDERATION AMOUNT']
    if any(indicator in text_upper or indicator in text_lower for indicator in sale_deed_indicators):
        return DocumentType.SALE_DEED, 0.6
    
    # 7/12 Extract patterns
    property_card_indicators = ['7/12', 'सातबारा', 'EXTRACT', 'TALUKA', 'SURVEY NUMBER', 'गट नंबर']
    if any(indicator in text_upper or indicator in text_lower for indicator in property_card_indicators):
        return DocumentType.PROPERTY_CARD_7_12, 0.6
    
    # No pattern matched
    return current_classification, 0.0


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
        # Increased timeout to handle large prompts (default is 60s, we use 180s)
        self.llm = OpenAI(
            model=openai_model, 
            api_key=openai_api_key,
            timeout=180.0,  # 3 minutes timeout for large requests
            max_retries=2   # Retry on transient failures
        )
        
        # === LLAMAPARSE OPTIMIZED CONFIGURATION ===
        # Best quality settings for Indian legal/identity documents
        self.parser = LlamaParse(
            api_key=llama_api_key,
            # Use premium mode for highest quality OCR (best for complex documents)
            premium_mode=True,
            # System prompt for maximum accuracy
            system_prompt=(
                "Extract ALL text with maximum accuracy from Indian legal/identity documents. "
                "This document may contain poor-quality embedded images with text. "
                "Extract ALL visible text from images with maximum accuracy. "
                "If text is unclear or partially visible, extract what you can see and mark uncertain parts. "
                "Include: document headers and titles, all names, addresses, dates, identification numbers "
                "(PAN, Aadhaar), property details, survey numbers, seals, signatures, and ALL text in tables and forms. "
                "Preserve exact text and spelling. Preserve all layout and structure. "
                "Handle English and Indian languages (Hindi, Marathi, Tamil, Telugu, Kannada, Gujarati, Bengali)."
            ),
            
            # Preserve table/form layout (important for forms and cards)
            do_not_unroll_columns=True,
            # High-resolution OCR for better quality on scanned documents
            high_res_ocr=True,
            # OCR language support for image processing (comma-separated for multiple languages)
            # Supports: English, Chinese, Japanese, and Indian languages
            language='en',  # English, Hindi, marathi for OCR
            # Use markdown for better structure preservation
            result_type="markdown",
            # Continuous mode for multi-page documents (returns single document with separators)
            continuous_mode=True,
            # Clear page separator for splitting pages later
            page_separator="\n\n---PAGE_BREAK---\n\n",
            # Never use cache: every file is parsed fresh (fixes same parsed text for different PDFs)
            invalidate_cache=True,
            do_not_cache=True,
        )
        
        # Track processed documents for consistency checking
        self.processed_documents: Dict[str, Dict[str, Any]] = {}
        self.person_profiles: Dict[str, Dict[str, Any]] = {}  # role -> profile data
    
    def parse_image(self, image_path: str, use_preprocessing: bool = True) -> str:
        """
        Parse image document using LlamaParse with optional preprocessing.
        Supports: JPG, JPEG, PNG, TIFF, BMP, GIF, WebP
        
        Args:
            image_path: Path to image file
            use_preprocessing: Whether to preprocess image for better OCR (default: True)
        
        Returns:
            Concatenated text from the image.
        """
        file_name = os.path.basename(image_path)
        extra_info = {"file_name": file_name}
        
        # Preprocess image for better OCR quality (if enabled and PIL available)
        processed_path = image_path
        temp_file = None
        
        if use_preprocessing and PIL_AVAILABLE:
            print(f"    → Preprocessing image for better OCR...")
            processed_path = preprocess_image_for_ocr(image_path)
            if processed_path != image_path:
                temp_file = processed_path  # Remember to clean up
        
        try:
            # LlamaParse supports images directly
            with open(processed_path, "rb") as f:
                documents = self.parser.load_data(f, extra_info=extra_info)
            
            # Extract text from documents, handling different response formats
            text_parts = []
            for doc in documents:
                try:
                    # Try direct .text attribute first
                    if hasattr(doc, 'text') and doc.text:
                        text_parts.append(doc.text)
                    # Try accessing as dict
                    elif isinstance(doc, dict) and 'text' in doc:
                        text_parts.append(doc['text'])
                    # Try get_text() method
                    elif hasattr(doc, 'get_text'):
                        text = doc.get_text()
                        if text:
                            text_parts.append(text)
                    # Try string conversion
                    else:
                        text_str = str(doc)
                        if text_str and text_str != str(type(doc)):
                            text_parts.append(text_str)
                except (AttributeError, KeyError, TypeError) as extract_error:
                    print(f"    ⚠️  Warning: Could not extract text from document part: {extract_error}")
                    # Try to get any available text representation
                    try:
                        if hasattr(doc, '__dict__'):
                            doc_dict = doc.__dict__
                            for key in ['text', 'content', 'markdown', 'markdown_text']:
                                if key in doc_dict and doc_dict[key]:
                                    text_parts.append(str(doc_dict[key]))
                                    break
                    except:
                        pass
            
            if not text_parts:
                raise ValueError(f"No text could be extracted from image {file_name}. LlamaParse may have failed to parse the image.")
            
            result = "\n\n".join(text_parts)
            
            # Clean up temp file
            if temp_file and os.path.exists(temp_file):
                try:
                    os.unlink(temp_file)
                except:
                    pass
            
            return result
            
        except Exception as e:
            # Clean up temp file on error
            if temp_file and os.path.exists(temp_file):
                try:
                    os.unlink(temp_file)
                except:
                    pass
            
            # Provide more helpful error message
            error_msg = str(e)
            if "'text'" in error_msg or "text" in error_msg.lower():
                print(f"  ⚠️  LlamaParse returned unexpected format for image: {file_name}")
                print(f"     Error: {error_msg}")
                print(f"     → This may indicate:")
                print(f"        - Image format not fully supported by LlamaParse")
                print(f"        - Image is corrupted or unreadable")
                print(f"        - LlamaParse API issue")
                print(f"     → Please check image quality and format")
            
            raise e
    
    def parse_any_document(self, file_path: str) -> Tuple[str, str]:
        """
        Parse any supported document type.
        
        Args:
            file_path: Path to the document (PDF or image)
            
        Returns:
            Tuple of (extracted_text, file_type)
        """
        file_type = get_file_type(file_path)
        
        if file_type == 'unsupported':
            raise ValueError(f"Unsupported file type: {file_path}. Supported: {SUPPORTED_EXTENSIONS}")
        
        if file_type == 'pdf':
            text = self.parse_document(file_path)
        else:  # image
            text = self.parse_image(file_path)
        
        return text, file_type
    
    def parse_document(self, pdf_path: str) -> str:
        """Parse PDF document using LlamaParse - returns concatenated text"""
        file_name = os.path.basename(pdf_path)
        extra_info = {"file_name": file_name}
        
        with open(pdf_path, "rb") as f:
            documents = self.parser.load_data(f, extra_info=extra_info)
        
        return "\n\n".join([doc.text for doc in documents])
    
    def parse_document_complete(self, pdf_path: str) -> Dict[str, Any]:
        """
        Parse entire PDF in ONE GO for maximum quality, then detect document boundaries.
        
        Strategy:
        1. Parse entire PDF as single document (better quality)
        2. Get full text with page markers
        3. Assess overall quality
        4. Return complete parsed text with metadata
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Dictionary with:
            - full_text: Complete parsed text
            - pages: List of page texts with page numbers
            - quality_score: Overall quality (0-1)
            - total_pages: Number of pages
            - char_count: Total characters
            - word_count: Total words
        """
        file_name = os.path.basename(pdf_path)
        # Unique request ID so LlamaParse never returns cached result for a different file
        request_id = f"{file_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        extra_info = {"file_name": file_name, "request_id": request_id}
        
        print(f"\n{'='*70}")
        print(f"PHASE 1: COMPLETE DOCUMENT PARSING (Maximum Quality)")
        print(f"{'='*70}")
        print(f"  → Parsing entire PDF: {file_name}")
        print(f"  → Strategy: Multi-layer parsing with quality checks")
        print(f"  → Layer 1: LlamaParse Premium mode")
        
        parsed_text = None
        parse_method = "LlamaParse"
        
        try:
            # === LAYER 1: LlamaParse Premium ===
            with open(pdf_path, "rb") as f:
                documents = self.parser.load_data(f, extra_info=extra_info)
            
            # Get initial text
            if documents:
                parsed_text = documents[0].text if len(documents) == 1 else "\n\n".join([d.text for d in documents])
            
            # Check quality
            initial_quality = self._assess_text_quality(parsed_text) if parsed_text else 0.0
            initial_length = len(parsed_text) if parsed_text else 0
            
            print(f"  → LlamaParse extracted {initial_length:,} chars (quality: {initial_quality:.2f})")
            
            # === QUALITY CHECK ===
            if not parsed_text or len(parsed_text) < 100:
                print(f"  ⚠️  Parsing produced insufficient text ({len(parsed_text) if parsed_text else 0} chars)")
                print(f"  → This PDF may be: (1) image-only with poor OCR, (2) encrypted, (3) corrupted")
                print(f"  → Recommendations:")
                print(f"     - Ensure PDF is not password-protected")
                print(f"     - Try higher DPI scan if source is scanned document")
                print(f"     - Check if PDF contains extractable text layer")
                print(f"     - Install: pip install PyMuPDF (for page counting)")
            elif initial_quality < 0.3:
                print(f"  ⚠️  Low quality detected ({initial_quality:.2f})")
                print(f"  → Text may contain OCR errors. Consider:")
                print(f"     - Re-scanning source document at higher DPI (300+ DPI)")
                print(f"     - Ensuring good image quality and contrast")
            else:
                print(f"  ✓ Using: {parse_method} ({len(parsed_text):,} chars)")
            
            # Continue with existing page-splitting logic below
            documents = documents if documents else []
            
            # LlamaParse with continuous_mode=True often returns ONE document containing all pages
            # with page_separator in the text. Split by separator to get actual page count.
            PAGE_SEPARATOR = "\n\n---PAGE_BREAK---\n\n"
            page_texts = []
            full_text_parts = []
            total_chars = 0
            total_words = 0
            quality_scores = []
            
            if len(documents) == 1:
                # LlamaParse with continuous_mode returns ONE document for the whole PDF
                # Split by page separator to get actual page-level text
                full_doc_text = documents[0].text if hasattr(documents[0], 'text') else str(documents[0])
                raw_metadata = getattr(documents[0], 'metadata', {}) if hasattr(documents[0], 'metadata') else {}
                
                print(f"  → LlamaParse returned 1 document ({len(full_doc_text):,} chars); splitting into pages...")
                
                # Split by configured page separator
                chunks = full_doc_text.split(PAGE_SEPARATOR)
                
                # Also try alternate separators if we still have only 1 chunk
                if len(chunks) <= 1:
                    for alt_sep in ["\n---PAGE_BREAK---\n", "\f", "\n\nPAGE ", "\n\nPage "]:
                        chunks = re.split(re.escape(alt_sep) if alt_sep not in ("\f",) else r"\f", full_doc_text)
                        if len(chunks) > 1:
                            break
                
                # Filter out empty chunks
                chunks = [c.strip() for c in chunks if c.strip()]
                
                # If still single chunk, get actual page count from PDF and split accordingly
                if len(chunks) <= 1 and len(full_doc_text) > 500:
                    actual_page_count = self._get_pdf_page_count(pdf_path)
                    if actual_page_count and actual_page_count > 1:
                        print(f"  → No page separator in text; using PDF page count: {actual_page_count} pages")
                        # Split text into that many roughly equal chunks (by character count)
                        chunk_size = (len(full_doc_text) + actual_page_count - 1) // actual_page_count
                        chunks = []
                        for i in range(actual_page_count):
                            start = i * chunk_size
                            end = min((i + 1) * chunk_size, len(full_doc_text))
                            chunk = full_doc_text[start:end].strip()
                            if chunk:
                                chunks.append(chunk)
                        if not chunks:
                            chunks = [full_doc_text]
                    elif len(full_doc_text) > 8000:
                        # No page count: infer by approximate size
                        approx_chars_per_page = 3000
                        n_pages = max(1, len(full_doc_text) // approx_chars_per_page)
                        chunk_size = len(full_doc_text) // n_pages
                        chunks = [full_doc_text[i:i + chunk_size].strip() for i in range(0, len(full_doc_text), chunk_size)]
                        chunks = [c for c in chunks if c]
                
                if not chunks:
                    chunks = [full_doc_text]
                
                for idx, page_text in enumerate(chunks):
                    page_num = idx + 1
                    quality = self._assess_text_quality(page_text)
                    quality_scores.append(quality)
                    page_info = {
                        "page_number": page_num,
                        "text": page_text,
                        "char_count": len(page_text),
                        "word_count": len(page_text.split()),
                        "quality_score": quality,
                        "metadata": raw_metadata
                    }
                    page_texts.append(page_info)
                    full_text_parts.append(f"\n\n{'='*60}\nPAGE {page_num}\n{'='*60}\n\n{page_text}")
                    total_chars += len(page_text)
                    total_words += len(page_text.split())
            else:
                # Multiple documents returned (one per page)
                for idx, doc in enumerate(documents):
                    page_text = doc.text if hasattr(doc, 'text') else str(doc)
                    page_num = idx + 1
                    quality = self._assess_text_quality(page_text)
                    quality_scores.append(quality)
                    page_info = {
                        "page_number": page_num,
                        "text": page_text,
                        "char_count": len(page_text),
                        "word_count": len(page_text.split()),
                        "quality_score": quality,
                        "metadata": getattr(doc, 'metadata', {}) if hasattr(doc, 'metadata') else {}
                    }
                    page_texts.append(page_info)
                    full_text_parts.append(f"\n\n{'='*60}\nPAGE {page_num}\n{'='*60}\n\n{page_text}")
                    total_chars += len(page_text)
                    total_words += len(page_text.split())
            
            full_text = "\n".join(full_text_parts)
            avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0
            
            # Quality assessment
            print(f"\n  ✓ Parsing Complete!")
            print(f"     Total Pages: {len(page_texts)}")
            print(f"     Total Characters: {total_chars:,}")
            print(f"     Total Words: {total_words:,}")
            print(f"     Average Quality: {avg_quality:.2f} ({'Excellent' if avg_quality > 0.8 else 'Good' if avg_quality > 0.6 else 'Fair' if avg_quality > 0.4 else 'Poor'})")
            
            # Show quality breakdown
            excellent = sum(1 for q in quality_scores if q > 0.8)
            good = sum(1 for q in quality_scores if 0.6 < q <= 0.8)
            fair = sum(1 for q in quality_scores if 0.4 < q <= 0.6)
            poor = sum(1 for q in quality_scores if q <= 0.4)
            
            print(f"\n     Quality Breakdown:")
            print(f"       Excellent (>0.8): {excellent} pages")
            print(f"       Good (0.6-0.8):   {good} pages")
            print(f"       Fair (0.4-0.6):   {fair} pages")
            print(f"       Poor (<0.4):      {poor} pages")
            
            # Show per-page quality (first 10, then summary)
            print(f"\n     Per-Page Quality (showing first 10):")
            for page_info in page_texts[:10]:
                quality_icon = "✓" if page_info['quality_score'] > 0.6 else "⚠️" if page_info['quality_score'] > 0.3 else "✗"
                print(f"       {quality_icon} Page {page_info['page_number']:2d}: {page_info['word_count']:4d} words, {page_info['char_count']:5d} chars (quality: {page_info['quality_score']:.2f})")
            
            if len(page_texts) > 10:
                print(f"       ... and {len(page_texts) - 10} more pages")
            
            result = {
                "full_text": full_text,
                "pages": page_texts,
                "quality_score": avg_quality,
                "total_pages": len(page_texts),
                "char_count": total_chars,
                "word_count": total_words,
                "quality_breakdown": {
                    "excellent": excellent,
                    "good": good,
                    "fair": fair,
                    "poor": poor
                },
                "source_file": pdf_path
            }
            
            print(f"\n  → Ready for document boundary detection")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            error_msg = str(e)
            
            # Check for API quota/credit limit errors
            if "exceeded" in error_msg.lower() or "maximum number of credits" in error_msg.lower() or "quota" in error_msg.lower():
                print(f"\n  🔴 LLAMAPARSE API QUOTA EXCEEDED")
                print(f"  {'='*70}")
                print(f"  Error: {error_msg}")
                print(f"\n  → Your LlamaParse API plan has reached its credit limit.")
                print(f"  → Solutions:")
                print(f"     1. Upgrade your LlamaParse plan at: https://cloud.llamaindex.ai/")
                print(f"     2. Wait for your quota to reset (usually monthly)")
                print(f"     3. Check your usage dashboard for remaining credits")
                print(f"     4. Consider using a different API key if you have multiple accounts")
                print(f"\n  → The document cannot be parsed without LlamaParse credits.")
                print(f"  → Please resolve the quota issue and try again.")
                print(f"  {'='*70}\n")
                
                # Return empty result structure
                return {
                    "full_text": "",
                    "pages": [],
                    "quality_score": 0.0,
                    "total_pages": 0,
                    "char_count": 0,
                    "word_count": 0,
                    "parse_method": "LlamaParse",
                    "error": "API quota exceeded",
                    "source_file": pdf_path
                }
            
            # Check for authentication errors
            elif "unauthorized" in error_msg.lower() or "invalid api key" in error_msg.lower() or "authentication" in error_msg.lower():
                print(f"\n  🔴 LLAMAPARSE AUTHENTICATION ERROR")
                print(f"  {'='*70}")
                print(f"  Error: {error_msg}")
                print(f"\n  → Your LlamaParse API key is invalid or expired.")
                print(f"  → Solutions:")
                print(f"     1. Check your API key in .env file")
                print(f"     2. Get a new API key from: https://cloud.llamaindex.ai/")
                print(f"     3. Ensure LLAMA_API_KEY is set correctly")
                print(f"  {'='*70}\n")
                raise
            
            # Other errors
            else:
                print(f"\n  ✗ Parsing failed: {error_msg}")
                print(f"  → Error type: {type(e).__name__}")
                print(f"  → This may be a temporary API issue or document format problem.")
                raise
    
    def detect_document_boundaries(self, parsed_data: Dict[str, Any]) -> DocumentBoundaries:
        """
        Detect document boundaries within the complete parsed text.
        
        Uses LLM to analyze the full text and identify where different documents
        start and end based on:
        - Document headers/titles
        - Key phrases (e.g., "INCOME TAX DEPARTMENT" → PAN card)
        - Format changes
        - Page breaks with different content
        
        Args:
            parsed_data: Result from parse_document_complete()
            
        Returns:
            DocumentBoundaries with detected segments
        """
        full_text = parsed_data["full_text"]
        pages = parsed_data["pages"]
        total_pages = len(pages)
        
        print(f"\n{'='*70}")
        print(f"PHASE 2: DOCUMENT BOUNDARY DETECTION")
        print(f"{'='*70}")
        print(f"  → Analyzing {total_pages} pages for document boundaries...")
        print(f"  → Total text length: {len(full_text):,} characters")
        
        # For very long documents, analyze in chunks
        # But first try to detect boundaries using page markers and key phrases
        
        # === STEP 1: Pattern-based boundary detection (fast and reliable) ===
        print(f"  → Step 1: Pattern-based boundary detection...")
        detected_boundaries = []
        
        # PAN number regex: 5 letters + 4 digits + 1 letter (e.g. ABCDE1234F, DFRPD5678M)
        pan_number_regex = re.compile(r'[A-Z]{5}[0-9]{4}[A-Z]')
        
        # Analyze each page for document indicators
        for page_info in pages:
            page_num = page_info["page_number"]
            page_text_raw = page_info["text"]
            page_text = page_text_raw.upper()  # Case-insensitive matching
            # Normalize for PAN number search (remove all whitespace so "DFR PD5678M" or "DFR\nPD5678M" matches)
            page_text_normalized = re.sub(r'\s+', '', page_text_raw.upper())
            
            # Check for document type indicators
            doc_type = None
            confidence = 0.0
            indicators = []
            
            # PAN Card: check regex first (strongest - actual PAN number), then phrases
            has_pan_number = bool(pan_number_regex.search(page_text_normalized))
            has_pan_phrases = any(phrase in page_text for phrase in [
                "INCOME TAX DEPARTMENT", "INCOME TAX DEPT", "INCOME TAX DEPARTMEN",  # last: OCR truncation
                "PERMANENT ACCOUNT NUMBER", "PERMANENT ACCOUNT NUMBER CARD", "PERMANENT ACCOUNT NO",
                "GOVT. OF INDIA", "INCOME TAX", "PAN CARD", "PAN CARD NO", "ACCOUNT NUMBER CARD"
            ])
            # Avoid false positive: "PAN" alone in deed context (e.g. "PAN number of seller")
            has_pan_context = "INCOME TAX" in page_text or "PERMANENT ACCOUNT" in page_text or has_pan_number
            
            if has_pan_number or has_pan_phrases or (("PAN" in page_text or "Permanent Account" in page_text) and has_pan_context):
                if doc_type is None:
                    doc_type = DocumentType.PAN_CARD
                    confidence = 0.92 if has_pan_number else 0.85
                    indicators.append("PAN" if has_pan_number else "INCOME TAX DEPARTMENT")
            
            # Aadhaar indicators
            if any(phrase in page_text for phrase in ["UIDAI", "आधार", "AADHAAR", "12 DIGIT", "UNIQUE IDENTIFICATION"]):
                if doc_type is None:
                    doc_type = DocumentType.AADHAAR_CARD
                    confidence = 0.85
                    indicators.append("UIDAI/AADHAAR")
            
            # Sale Deed indicators
            if any(phrase in page_text for phrase in ["SALE DEED", "विक्री करारनामा", "SUB-REGISTRAR", "CONSIDERATION", "REGISTRATION"]):
                if doc_type is None:
                    doc_type = DocumentType.SALE_DEED
                    confidence = 0.80
                    indicators.append("SALE DEED")
            
            # Gift Deed: require strong indicators (avoid "GIFT" alone matching random text)
            if any(phrase in page_text for phrase in ["GIFT DEED", "गिफ्ट डीड", "GIFT DEED", "DONOR", "DONEE", "GIFTED BY"]):
                if doc_type is None:
                    doc_type = DocumentType.GIFT_DEED
                    confidence = 0.80
                    indicators.append("GIFT DEED")
            
            # 7/12 Extract indicators
            if any(phrase in page_text for phrase in ["7/12", "सातबारा", "SURVEY NUMBER", "TALUKA", "VILLAGE", "KHATA"]):
                if doc_type is None:
                    doc_type = DocumentType.PROPERTY_CARD_7_12
                    confidence = 0.80
                    indicators.append("7/12")
            
            # Encumbrance indicators
            if any(phrase in page_text for phrase in ["ENCUMBRANCE", "भारमुक्तता", "ENCUMBRANCE CERTIFICATE"]):
                if doc_type is None:
                    doc_type = DocumentType.ENCUMBRANCE_CERTIFICATE
                    confidence = 0.80
                    indicators.append("ENCUMBRANCE")
            
            # If we found a document type, check if it's a new document or continuation
            if doc_type:
                # Check if this continues the previous boundary or starts a new one
                if detected_boundaries and detected_boundaries[-1]["detected_type"] == doc_type:
                    # Continue previous document
                    detected_boundaries[-1]["end_page"] = page_num
                    detected_boundaries[-1]["key_indicators"].extend([i for i in indicators if i not in detected_boundaries[-1]["key_indicators"]])
                else:
                    # New document starts
                    detected_boundaries.append({
                        "start_page": page_num,
                        "end_page": page_num,
                        "detected_type": doc_type,
                        "confidence": confidence,
                        "key_indicators": indicators,
                        "estimated_pages": 1
                    })
        
        # === STEP 2: Use LLM for refinement if pattern detection found boundaries ===
        if detected_boundaries:
            print(f"  → Pattern detection found {len(detected_boundaries)} document(s)")
            print(f"  → Step 2: Refining boundaries with LLM...")
            
            # Build page-by-page summary for LLM (enough text so PAN/Aadhaar phrases are visible)
            page_summaries = []
            for page_info in pages[:min(50, len(pages))]:  # Limit to first 50 pages for token efficiency
                page_text = page_info["text"][:800]  # First 800 chars so "INCOME TAX DEPARTMENT" etc. are visible
                page_summaries.append(f"Page {page_info['page_number']}: {page_text[:600]}...")
            
            analysis_text = "\n".join(page_summaries)
        else:
            # No pattern matches - use LLM with full page analysis
            print(f"  → No pattern matches found, using LLM for full analysis...")
            
            # Build page-by-page analysis (more efficient than sampling)
            page_analyses = []
            for page_info in pages:
                page_text = page_info["text"]
                # Use first 1000 chars of each page for analysis
                page_analyses.append(f"=== PAGE {page_info['page_number']} ===\n{page_text[:1000]}\n")
            
            analysis_text = "\n".join(page_analyses[:min(50, len(page_analyses))])  # Limit to 50 pages
        
        # Create prompt for boundary detection
        pattern_hint = ""
        if detected_boundaries:
            pattern_hint = f"""
            **IMPORTANT: Pattern-based detection found {len(detected_boundaries)} potential document(s):**
            {chr(10).join([f"  - {b['detected_type'].value}: Pages {b['start_page']}-{b['end_page']} (indicators: {', '.join(b['key_indicators'])})" for b in detected_boundaries])}
            
            Please VERIFY and REFINE these boundaries. You may:
            - Adjust page ranges if needed
            - Split documents if one boundary contains multiple documents
            - Add missing documents that pattern detection missed
            - Increase confidence if you confirm the pattern detection
            """
        
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DocumentBoundaries,
            llm=self.llm,
            prompt_template_str=f"""
            You are analyzing a parsed PDF document that contains MULTIPLE different documents.
            Your task is to identify where each document starts and ends.
            
            The document contains {{total_pages}} pages total.
            {pattern_hint}
            
            **Document Types to Look For:**
            - Identity: pan_card or permanent account number, aadhaar_card, voter_id, passport, driving_license
            - Property: sale_deed, gift_deed, property_card_7_12, encumbrance_certificate, property_tax_receipt
            - NOCs: society_noc, bank_noc, municipal_noc
            - Others: mutation_entry, power_of_attorney, unknown
            
            **Key Indicators:**
            - PAN Card: "INCOME TAX DEPARTMENT", "PERMANENT ACCOUNT NUMBER", PAN format (ABCDE1234F)
            - Aadhaar: "UIDAI", "आधार", 12-digit number pattern
            - Sale Deed: "SALE DEED", "विक्री करारनामा", "SUB-REGISTRAR", "CONSIDERATION AMOUNT"
            - Gift Deed: "GIFT DEED", "गिफ्ट डीड", "DONOR", "DONEE"
            - 7/12 Extract: "7/12", "सातबारा", "SURVEY NUMBER", "TALUKA", "VILLAGE"
            - Encumbrance: "ENCUMBRANCE CERTIFICATE", "भारमुक्तता प्रमाणपत्र"
            
            **Boundary Detection Rules:**
            1. Look for document headers/titles at page starts
            2. Identity documents (PAN, Aadhaar) are typically 1-2 pages
            3. Property documents (Sale Deed, Gift Deed, 7/12) can span multiple pages (5-50 pages)
            4. When you see a new document header/key phrase, that's a boundary
            5. Page breaks with different content types indicate boundaries
            6. Analyze page-by-page - each page may belong to a different document
            
            **CRITICAL - Identity documents (PAN / Aadhaar):**
            - You MUST list a SEPARATE boundary for EVERY PAN card and EVERY Aadhaar card present in the text.
            - If ANY page contains "INCOME TAX DEPARTMENT", "PERMANENT ACCOUNT NUMBER", or a PAN format (e.g. ABCDE1234F), you MUST include a pan_card boundary for that page. Do NOT merge PAN into a sale_deed or other type.
            - If ANY page contains "UIDAI", "AADHAAR", "आधार", or 12-digit Aadhaar number, you MUST include an aadhaar_card boundary. Do NOT merge Aadhaar into other documents.
            - A single page can contain BOTH identity text and property text; in that case output TWO boundaries (e.g. one pan_card for that page and one sale_deed for that page) so PAN is never missing.
            
            **Page-by-Page Analysis:**
            {{analysis_text}}
            
            **CRITICAL: You MUST return ALL required fields for each boundary:**
            
            For EACH boundary in the "boundaries" list, you MUST include:
            - start_page: int (starting page number, 1-indexed)
            - end_page: int (ending page number, 1-indexed)
            - detected_type: DocumentType enum value (e.g., "pan_card", "sale_deed", "gift_deed", "aadhaar_card")
            - confidence: float (0.0 to 1.0, your confidence in this detection)
            - key_indicators: List[str] (at least 1-3 key phrases that identify this document)
            - estimated_pages: int (estimated pages for this document type)
            
            At the TOP LEVEL, you MUST include:
            - boundaries: List[DocumentBoundary] (all detected boundaries)
            - total_segments: int (count of boundaries, must equal len(boundaries))
            - coverage_pages: int (total pages covered by all boundaries)
            - notes: str (brief explanation of detection process, at least 10 characters)
            
            **Your Task:**
            Analyze the page-by-page content above and identify ALL document boundaries.
            Return COMPLETE data with ALL required fields.
            Be AGGRESSIVE in detecting boundaries - if you see different document types, create separate boundaries.
            """
        )
        
        try:
            result = program(
                total_pages=total_pages,
                analysis_text=analysis_text[:50000]  # Limit to avoid token limits
            )
            
            # Validate and repair result if needed
            result = self._repair_boundary_result(result, total_pages)
            
            # If LLM returned only "unknown" or low confidence, use pattern-detected boundaries
            if detected_boundaries and (
                len(result.boundaries) == 0 or 
                all(b.detected_type == DocumentType.UNKNOWN for b in result.boundaries) or
                all(b.confidence < 0.5 for b in result.boundaries)
            ):
                print(f"  → LLM detection was weak, using pattern-detected boundaries...")
                # Convert pattern boundaries to DocumentBoundary objects
                pattern_boundaries = []
                for b in detected_boundaries:
                    pattern_boundaries.append(DocumentBoundary(
                        start_page=b["start_page"],
                        end_page=b["end_page"],
                        detected_type=b["detected_type"],
                        confidence=b["confidence"],
                        key_indicators=b["key_indicators"],
                        estimated_pages=b["end_page"] - b["start_page"] + 1
                    ))
                
                # Calculate coverage
                all_pages = set()
                for b in pattern_boundaries:
                    all_pages.update(range(b.start_page, b.end_page + 1))
                coverage = len(all_pages)
                
                result = DocumentBoundaries(
                    boundaries=pattern_boundaries,
                    total_segments=len(pattern_boundaries),
                    coverage_pages=coverage,
                    notes=f"Pattern-based detection found {len(pattern_boundaries)} document(s)"
                )
            else:
                # LLM returned boundaries - but it often DROPS PAN/Aadhaar. Merge in any identity doc boundaries from post-pass.
                result_pan_pages = set()
                result_aadhaar_pages = set()
                for b in result.boundaries:
                    if b.detected_type == DocumentType.PAN_CARD:
                        result_pan_pages.update(range(b.start_page, b.end_page + 1))
                    if b.detected_type == DocumentType.AADHAAR_CARD:
                        result_aadhaar_pages.update(range(b.start_page, b.end_page + 1))
                
                to_add = []
                for b in detected_boundaries:
                    if b["detected_type"] == DocumentType.PAN_CARD:
                        missing = [p for p in range(b["start_page"], b["end_page"] + 1) if p not in result_pan_pages]
                        if missing:
                            to_add.append(DocumentBoundary(
                                start_page=b["start_page"],
                                end_page=b["end_page"],
                                detected_type=DocumentType.PAN_CARD,
                                confidence=b["confidence"],
                                key_indicators=b["key_indicators"],
                                estimated_pages=b["end_page"] - b["start_page"] + 1
                            ))
                            result_pan_pages.update(missing)
                            print(f"  → Merged PAN boundary (pages {b['start_page']}-{b['end_page']}) from pattern - LLM had dropped it")
                    elif b["detected_type"] == DocumentType.AADHAAR_CARD:
                        missing = [p for p in range(b["start_page"], b["end_page"] + 1) if p not in result_aadhaar_pages]
                        if missing:
                            to_add.append(DocumentBoundary(
                                start_page=b["start_page"],
                                end_page=b["end_page"],
                                detected_type=DocumentType.AADHAAR_CARD,
                                confidence=b["confidence"],
                                key_indicators=b["key_indicators"],
                                estimated_pages=b["end_page"] - b["start_page"] + 1
                            ))
                            result_aadhaar_pages.update(missing)
                            print(f"  → Merged Aadhaar boundary (pages {b['start_page']}-{b['end_page']}) from pattern - LLM had dropped it")
                
                if to_add:
                    merged_boundaries = result.boundaries + to_add
                    all_covered = set()
                    for b in merged_boundaries:
                        all_covered.update(range(b.start_page, b.end_page + 1))
                    result = DocumentBoundaries(
                        boundaries=merged_boundaries,
                        total_segments=result.total_segments + len(to_add),
                        coverage_pages=len(all_covered),
                        notes=result.notes + f"; merged {len(to_add)} identity doc boundary(ies) from pattern"
                    )
            
            # === STEP 3: Post-merge pattern scan - ensure no page with PAN/Aadhaar is ever missed ===
            result_pan_pages = set()
            result_aadhaar_pages = set()
            for b in result.boundaries:
                if b.detected_type == DocumentType.PAN_CARD:
                    result_pan_pages.update(range(b.start_page, b.end_page + 1))
                if b.detected_type == DocumentType.AADHAAR_CARD:
                    result_aadhaar_pages.update(range(b.start_page, b.end_page + 1))
            post_add = []
            for page_info in pages:
                page_num = page_info["page_number"]
                page_text_raw = page_info["text"]
                page_text = page_text_raw.upper()
                page_text_norm = re.sub(r'\s+', '', page_text_raw.upper())
                has_pan_num = bool(pan_number_regex.search(page_text_norm))
                has_pan_phrase = any(p in page_text for p in [
                    "INCOME TAX DEPARTMENT", "INCOME TAX DEPT", "PERMANENT ACCOUNT NUMBER",
                    "PERMANENT ACCOUNT NUMBER CARD", "PERMANENT ACCOUNT NO", "GOVT. OF INDIA",
                    "INCOME TAX", "PAN CARD", "PAN CARD NO", "ACCOUNT NUMBER CARD",
                    "INCOME TAX DEPARTMEN"  # OCR truncation
                ])
                has_pan_ctx = "INCOME TAX" in page_text or "PERMANENT ACCOUNT" in page_text or has_pan_num
                if (has_pan_num or has_pan_phrase or (("PAN" in page_text or "Permanent Account" in page_text) and has_pan_ctx)) and page_num not in result_pan_pages:
                    post_add.append(DocumentBoundary(
                        start_page=page_num,
                        end_page=page_num,
                        detected_type=DocumentType.PAN_CARD,
                        confidence=0.88,
                        key_indicators=["PAN (post-scan)"],
                        estimated_pages=1
                    ))
                    result_pan_pages.add(page_num)
                    print(f"  → Post-scan: added PAN boundary for page {page_num} (was missed)")
                if any(phrase in page_text for phrase in ["UIDAI", "आधार", "AADHAAR", "12 DIGIT", "UNIQUE IDENTIFICATION"]) and page_num not in result_aadhaar_pages:
                    post_add.append(DocumentBoundary(
                        start_page=page_num,
                        end_page=page_num,
                        detected_type=DocumentType.AADHAAR_CARD,
                        confidence=0.85,
                        key_indicators=["Aadhaar (post-scan)"],
                        estimated_pages=1
                    ))
                    result_aadhaar_pages.add(page_num)
                    print(f"  → Post-scan: added Aadhaar boundary for page {page_num} (was missed)")
            if post_add:
                final_boundaries = result.boundaries + post_add
                all_covered = set()
                for b in final_boundaries:
                    all_covered.update(range(b.start_page, b.end_page + 1))
                result = DocumentBoundaries(
                    boundaries=final_boundaries,
                    total_segments=result.total_segments + len(post_add),
                    coverage_pages=len(all_covered),
                    notes=result.notes + f"; post-scan added {len(post_add)} identity boundary(ies)"
                )
            
            print(f"\n  ✓ Boundary Detection Complete!")
            print(f"     Segments Found: {result.total_segments}")
            print(f"     Pages Covered: {result.coverage_pages}/{total_pages}")
            
            for idx, boundary in enumerate(result.boundaries, 1):
                indicators_str = ", ".join(boundary.key_indicators[:3]) if boundary.key_indicators else "none"
                print(f"     [{idx}] {boundary.detected_type.value}: Pages {boundary.start_page}-{boundary.end_page} "
                      f"(conf: {boundary.confidence:.2f}, indicators: {indicators_str})")
            
            print(f"{'='*70}\n")
            
            return result
            
        except ValidationError as ve:
            print(f"  ⚠️  Boundary detection validation error (incomplete LLM response)")
            print(f"  → Attempting to repair incomplete response...")
            
            # Try to extract raw data from validation error
            raw_data = None
            try:
                # ValidationError.errors() returns list of error dicts
                errors = ve.errors()
                boundaries_list = []
                top_level_data = {}
                
                # Collect all boundary data from errors
                for error in errors:
                    loc = error.get('loc', ())
                    input_val = error.get('input_value')
                    
                    # Check if this is a top-level field error
                    if len(loc) == 1:
                        field_name = loc[0]
                        if field_name in ['total_segments', 'coverage_pages', 'notes']:
                            top_level_data[field_name] = input_val if input_val else None
                    
                    # Check if this is a boundary field error
                    elif len(loc) >= 2 and loc[0] == 'boundaries':
                        boundary_idx = loc[1] if len(loc) > 1 else 0
                        field_name = loc[2] if len(loc) > 2 else None
                        
                        # Ensure we have a slot for this boundary
                        while len(boundaries_list) <= boundary_idx:
                            boundaries_list.append({})
                        
                        # If input_value is a dict (like {'start_page': 1, 'end_page': 38}), merge it
                        if isinstance(input_val, dict):
                            boundaries_list[boundary_idx].update(input_val)
                        elif field_name:
                            # Individual field error
                            boundaries_list[boundary_idx][field_name] = input_val
                
                # Also check if there's a top-level 'boundaries' key in any error
                for error in errors:
                    input_val = error.get('input_value')
                    if isinstance(input_val, dict) and 'boundaries' in input_val:
                        # Found complete structure
                        raw_data = input_val.copy()
                        if 'total_segments' not in raw_data:
                            raw_data['total_segments'] = len(raw_data['boundaries'])
                        break
                
                # If we collected boundaries from individual errors, construct the structure
                if not raw_data and boundaries_list:
                    raw_data = {
                        'boundaries': boundaries_list,
                        'total_segments': top_level_data.get('total_segments', len(boundaries_list)),
                        'coverage_pages': top_level_data.get('coverage_pages', total_pages),
                        'notes': top_level_data.get('notes', f"Repaired from {len(boundaries_list)} boundary error(s)")
                    }
                
                # If still no data, try to get from error string
                if not raw_data:
                    error_str = str(ve)
                    # Try to find JSON-like structure in error (look for boundaries array)
                    json_match = re.search(r'\{"boundaries"\s*:\s*\[.*?\]', error_str, re.DOTALL)
                    if json_match:
                        # Try to complete the JSON
                        partial_json = json_match.group() + '}'
                        try:
                            raw_data = json.loads(partial_json)
                        except:
                            # Try to extract individual boundary objects
                            boundary_matches = re.findall(r"\{'start_page':\s*(\d+),\s*'end_page':\s*(\d+)\}", error_str)
                            if boundary_matches:
                                boundaries_list = []
                                for start, end in boundary_matches:
                                    boundaries_list.append({
                                        'start_page': int(start),
                                        'end_page': int(end)
                                    })
                                raw_data = {
                                    'boundaries': boundaries_list,
                                    'total_segments': len(boundaries_list),
                                    'coverage_pages': total_pages,
                                    'notes': f"Repaired from error message: {len(boundaries_list)} boundary(ies)"
                                }
            except Exception as extract_error:
                print(f"  → Could not extract raw data: {extract_error}")
            
            # Try to repair from raw data
            if raw_data:
                try:
                    repaired = self._repair_boundary_from_raw(raw_data, total_pages)
                    if repaired:
                        print(f"  ✓ Successfully repaired boundary data!")
                        return repaired
                except Exception as repair_error:
                    print(f"  → Repair failed: {repair_error}")
            
            # Fallback: use pattern-detected boundaries if available, otherwise single segment
            if detected_boundaries:
                print(f"  → Using pattern-detected boundaries as fallback...")
                pattern_boundaries = []
                for b in detected_boundaries:
                    pattern_boundaries.append(DocumentBoundary(
                        start_page=b["start_page"],
                        end_page=b["end_page"],
                        detected_type=b["detected_type"],
                        confidence=b["confidence"],
                        key_indicators=b["key_indicators"],
                        estimated_pages=b["end_page"] - b["start_page"] + 1
                    ))
                
                all_pages = set()
                for b in pattern_boundaries:
                    all_pages.update(range(b.start_page, b.end_page + 1))
                coverage = len(all_pages)
                
                return DocumentBoundaries(
                    boundaries=pattern_boundaries,
                    total_segments=len(pattern_boundaries),
                    coverage_pages=coverage,
                    notes=f"Pattern-based detection (LLM validation failed)"
                )
            else:
                print(f"  → Using fallback: treating entire document as single segment")
                return DocumentBoundaries(
                    boundaries=[
                        DocumentBoundary(
                            start_page=1,
                            end_page=total_pages,
                            detected_type=DocumentType.UNKNOWN,
                            confidence=0.0,
                            key_indicators=["Fallback: entire document treated as single segment"],
                            estimated_pages=total_pages
                        )
                    ],
                    total_segments=1,
                    coverage_pages=total_pages,
                    notes=f"Boundary detection validation failed. Using entire document as single segment."
                )
            
        except Exception as e:
            print(f"  ✗ Boundary detection failed: {e}")
            # Fallback: use pattern-detected boundaries if available
            if detected_boundaries:
                print(f"  → Using pattern-detected boundaries as fallback...")
                pattern_boundaries = []
                for b in detected_boundaries:
                    pattern_boundaries.append(DocumentBoundary(
                        start_page=b["start_page"],
                        end_page=b["end_page"],
                        detected_type=b["detected_type"],
                        confidence=b["confidence"],
                        key_indicators=b["key_indicators"],
                        estimated_pages=b["end_page"] - b["start_page"] + 1
                    ))
                
                all_pages = set()
                for b in pattern_boundaries:
                    all_pages.update(range(b.start_page, b.end_page + 1))
                coverage = len(all_pages)
                
                return DocumentBoundaries(
                    boundaries=pattern_boundaries,
                    total_segments=len(pattern_boundaries),
                    coverage_pages=coverage,
                    notes=f"Pattern-based detection (LLM failed: {str(e)[:100]})"
                )
            else:
                # Final fallback: create one boundary for entire document
                return DocumentBoundaries(
                    boundaries=[
                        DocumentBoundary(
                            start_page=1,
                            end_page=total_pages,
                            detected_type=DocumentType.UNKNOWN,
                            confidence=0.0,
                            key_indicators=["Fallback: entire document treated as single segment"],
                            estimated_pages=total_pages
                        )
                    ],
                    total_segments=1,
                    coverage_pages=total_pages,
                    notes=f"Boundary detection failed: {str(e)[:200]}. Using entire document as single segment."
                )
    
    def _repair_boundary_from_raw(self, raw_data: Dict[str, Any], total_pages: int) -> Optional[DocumentBoundaries]:
        """
        Repair boundary data from raw (incomplete) LLM response.
        """
        try:
            boundaries_raw = raw_data.get('boundaries', [])
            if not boundaries_raw:
                return None
            
            repaired_boundaries = []
            for b_raw in boundaries_raw:
                # Extract available fields
                start_page = int(b_raw.get('start_page', 1))
                end_page = int(b_raw.get('end_page', total_pages))
                page_count = end_page - start_page + 1
                
                # Try to detect type from provided field or infer from context
                detected_type_str = b_raw.get('detected_type')
                if not detected_type_str:
                    # Try to infer from page range
                    # Identity docs are typically 1-2 pages
                    # Property docs are typically 5-50 pages
                    if page_count <= 2:
                        detected_type_str = 'unknown'  # Could be PAN, Aadhaar, etc. - will be reclassified later
                    elif page_count >= 5:
                        detected_type_str = 'sale_deed'  # Most likely property document
                    else:
                        detected_type_str = 'unknown'
                
                # Convert string to DocumentType enum
                try:
                    detected_type = DocumentType(detected_type_str)
                except (ValueError, KeyError):
                    detected_type = DocumentType.UNKNOWN
                
                # Get confidence or default
                confidence = b_raw.get('confidence', 0.5)
                if confidence > 1.0:
                    confidence = confidence / 100.0  # Convert percentage to 0-1
                
                # Get key indicators or generate default
                key_indicators = b_raw.get('key_indicators', [])
                if not key_indicators:
                    key_indicators = [f"Pages {start_page}-{end_page}"]
                
                # Calculate estimated pages
                estimated_pages = b_raw.get('estimated_pages', end_page - start_page + 1)
                
                repaired_boundary = DocumentBoundary(
                    start_page=start_page,
                    end_page=end_page,
                    detected_type=detected_type,
                    confidence=float(confidence),
                    key_indicators=key_indicators if isinstance(key_indicators, list) else [str(key_indicators)],
                    estimated_pages=estimated_pages
                )
                repaired_boundaries.append(repaired_boundary)
            
            # Calculate coverage
            if repaired_boundaries:
                all_pages = set()
                for b in repaired_boundaries:
                    all_pages.update(range(b.start_page, b.end_page + 1))
                coverage = len(all_pages)
            else:
                coverage = total_pages
            
            # Get or calculate top-level fields
            total_segments = raw_data.get('total_segments', len(repaired_boundaries))
            coverage_pages = raw_data.get('coverage_pages', coverage)
            notes = raw_data.get('notes', f"Repaired: Detected {len(repaired_boundaries)} document segment(s)")
            
            if not notes or len(notes.strip()) < 10:
                notes = f"Repaired boundary detection: {len(repaired_boundaries)} segment(s) found"
            
            return DocumentBoundaries(
                boundaries=repaired_boundaries,
                total_segments=int(total_segments),
                coverage_pages=int(coverage_pages),
                notes=str(notes)
            )
            
        except Exception as e:
            print(f"  → Repair from raw data failed: {e}")
            return None
    
    def _repair_boundary_result(self, result: DocumentBoundaries, total_pages: int) -> DocumentBoundaries:
        """
        Repair incomplete boundary detection results by filling in missing fields.
        """
        repaired_boundaries = []
        
        for boundary in result.boundaries:
            # Ensure all required fields are present
            repaired_boundary = DocumentBoundary(
                start_page=boundary.start_page if hasattr(boundary, 'start_page') else 1,
                end_page=boundary.end_page if hasattr(boundary, 'end_page') else total_pages,
                detected_type=boundary.detected_type if hasattr(boundary, 'detected_type') else DocumentType.UNKNOWN,
                confidence=boundary.confidence if hasattr(boundary, 'confidence') else 0.5,
                key_indicators=boundary.key_indicators if hasattr(boundary, 'key_indicators') and boundary.key_indicators else ["Unknown document"],
                estimated_pages=boundary.estimated_pages if hasattr(boundary, 'estimated_pages') else (boundary.end_page - boundary.start_page + 1) if hasattr(boundary, 'end_page') and hasattr(boundary, 'start_page') else 1,
                start_char_index=boundary.start_char_index if hasattr(boundary, 'start_char_index') else None,
                end_char_index=boundary.end_char_index if hasattr(boundary, 'end_char_index') else None
            )
            repaired_boundaries.append(repaired_boundary)
        
        # Calculate coverage
        if repaired_boundaries:
            coverage = max(b.start_page for b in repaired_boundaries) - min(b.start_page for b in repaired_boundaries) + 1
            coverage = max(coverage, max(b.end_page for b in repaired_boundaries) - min(b.start_page for b in repaired_boundaries) + 1)
        else:
            coverage = total_pages
        
        # Ensure top-level fields
        repaired_result = DocumentBoundaries(
            boundaries=repaired_boundaries,
            total_segments=result.total_segments if hasattr(result, 'total_segments') else len(repaired_boundaries),
            coverage_pages=result.coverage_pages if hasattr(result, 'coverage_pages') else coverage,
            notes=result.notes if hasattr(result, 'notes') and result.notes else f"Detected {len(repaired_boundaries)} document segment(s)"
        )
        
        return repaired_result
    
    def parse_document_pages(self, pdf_path: str) -> List[Dict[str, Any]]:
        """
        Parse PDF document and return page-level data with quality assessment.
        Each page is returned as a dictionary with text and metadata.
        
        Args:
            pdf_path: Path to PDF file
        
        Returns:
            List of dictionaries, each containing:
            - text: Extracted text from the page
            - page_number: Page number (if available)
            - metadata: Additional metadata
            - quality_score: Estimated text extraction quality (0-1)
        """
        file_name = os.path.basename(pdf_path)
        extra_info = {"file_name": file_name}
        
        print(f"  → Parsing PDF with LlamaParse (Premium mode)...")
        
        try:
            with open(pdf_path, "rb") as f:
                documents = self.parser.load_data(f, extra_info=extra_info)
            
            pages = []
            total_quality = 0.0
            
            for idx, doc in enumerate(documents):
                text = doc.text if hasattr(doc, 'text') else str(doc)
                
                # Assess extraction quality
                quality_score = self._assess_text_quality(text)
                total_quality += quality_score
                
                page_data = {
                    "text": text,
                    "page_number": idx + 1,  # 1-indexed
                    "metadata": getattr(doc, 'metadata', {}) if hasattr(doc, 'metadata') else {},
                    "quality_score": quality_score,
                    "char_count": len(text),
                    "word_count": len(text.split())
                }
                pages.append(page_data)
            
            # Calculate average quality
            avg_quality = total_quality / len(pages) if pages else 0.0
            
            print(f"  → Parsed {len(pages)} page(s)")
            print(f"  → Average quality score: {avg_quality:.2f}")
            
            # Print per-page quality
            for page in pages:
                quality_indicator = "✓" if page['quality_score'] > 0.6 else "⚠️" if page['quality_score'] > 0.3 else "✗"
                print(f"     {quality_indicator} Page {page['page_number']}: {page['word_count']} words (quality: {page['quality_score']:.2f})")
            
            return pages
            
        except Exception as e:
            print(f"  ✗ Parsing error: {e}")
            raise
    
    def _get_pdf_page_count(self, pdf_path: str) -> Optional[int]:
        """
        Get actual page count from PDF file (for splitting single-doc parse into pages).
        Uses PyMuPDF (fitz) if available, else returns None.
        """
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(pdf_path)
            try:
                return len(doc)
            finally:
                doc.close()
        except ImportError:
            pass
        except Exception:
            pass
        return None
    
    def _assess_text_quality(self, text: str) -> float:
        """
        Assess the quality of extracted text.
        Returns a score from 0 (poor) to 1 (excellent).
        
        Factors:
        - Text length (too short = poor extraction)
        - Readable characters ratio
        - Word-like patterns
        - Presence of garbage characters
        """
        if not text or len(text) < 10:
            return 0.0
        
        score = 0.0
        
        # 1. Length check (max 0.3 points)
        char_count = len(text)
        if char_count > 500:
            score += 0.3
        elif char_count > 200:
            score += 0.2
        elif char_count > 50:
            score += 0.1
        
        # 2. Readable characters ratio (max 0.3 points)
        # Count alphanumeric and common punctuation
        readable_chars = sum(1 for c in text if c.isalnum() or c in ' .,;:!?\n\t-/()[]')
        readable_ratio = readable_chars / len(text)
        score += readable_ratio * 0.3
        
        # 3. Word-like patterns (max 0.2 points)
        words = text.split()
        if len(words) > 10:
            # Check if words look reasonable (mostly alphanumeric)
            valid_words = sum(1 for w in words if any(c.isalnum() for c in w))
            word_quality = valid_words / len(words)
            score += word_quality * 0.2
        
        # 4. No excessive garbage (max 0.2 points)
        # Check for OCR artifacts (sequences of random special chars)
        garbage_patterns = [
            r'[^\w\s]{5,}',  # 5+ consecutive special chars
            r'(.)\1{10,}',   # Same char repeated 10+ times
        ]
        garbage_count = sum(len(re.findall(pattern, text)) for pattern in garbage_patterns)
        if garbage_count == 0:
            score += 0.2
        elif garbage_count < 3:
            score += 0.1
        
        return min(score, 1.0)
    
    def detect_language(self, text: str) -> LanguageDetection:
        """Detect the language of the text"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=LanguageDetection,
            llm=self.llm,
            prompt_template_str="""
            Detect the primary language of the following text.
            
            Identify:
            - Language code (ISO 639-1): en, mr, hi, ta, te, kn, gu, pa, bn, or, as, etc.
            - Full language name
            - Confidence score (0-1)
            - Whether translation to English is needed (true if not English)
            
            Text sample (first 2000 characters):
            {text_sample}
            
            Return the language detection result.
            """
        )
        
        text_sample = text[:2000] if text else ""
        return program(text_sample=text_sample)
    
    def translate_to_english(self, text: str, source_language: str) -> str:
        """Translate text to English using LLM"""
        if not text or len(text.strip()) < 10:
            return text
        
        # If already English, return as is
        if source_language.lower() in ['en', 'english']:
            return text
        
        prompt = f"""
        Translate the following text from {source_language} to English.
        Preserve all:
        - Names (person names, place names, organization names)
        - Numbers and dates
        - Technical terms and document-specific terminology
        - Formatting and structure
        
        Only translate the language, do not modify:
        - Names of people
        - Names of places
        - Numbers, dates, amounts
        - Document numbers, registration numbers, etc.
        
        Text to translate:
        {text[:8000]}
        
        Provide only the English translation, no explanations.
        """
        
        try:
            response = self.llm.complete(prompt)
            translated = str(response).strip()
            return translated
        except Exception as e:
            print(f"Translation error: {e}, returning original text")
            return text
    
    def detect_entities_in_document(self, text: str, doc_type: DocumentType) -> List[DocumentEntity]:
        """Detect entities (persons, organizations) in document to help separate multiple documents"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DocumentEntitiesList,
            llm=self.llm,
            prompt_template_str="""
            Detect key entities (persons, organizations) in this {doc_type} document.
            
            Extract:
            - Person names (buyer, seller, owner, applicant, etc.)
            - Organization names (if any)
            - Property identifiers (if relevant)
            
            For each entity, identify:
            - entity_type: 'person' or 'organization'
            - name: Full name as written
            - role: 'buyer', 'seller', 'owner', 'applicant', 'witness', etc.
            - confidence: How confident you are (0-1)
            
            This helps identify if multiple documents of the same type belong to different people.
            
            Document text:
            {text}
            
            Return a list of entities found.
            """
        )
        
        try:
            result = program(doc_type=doc_type.value, text=text[:6000])
            if hasattr(result, 'entities'):
                return result.entities
            elif isinstance(result, list):
                return result
            else:
                return []
        except Exception as e:
            print(f"Entity detection error: {e}")
            return []
    
    def classify_document(self, parsed_text: str) -> DocumentClassification:
        """Classify the document type from parsed text"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DocumentClassification,
            llm=self.llm,
            prompt_template_str="""
            You are an expert document classifier for Indian documents, especially identity and property documents.
            
            Analyze the following document text carefully and classify it into one of these types:
            
            **IDENTITY DOCUMENTS:**
            - aadhaar_card: Aadhaar card (आधार कार्ड) - Look for 12-digit Aadhaar number, UIDAI logo
            - pan_card: PAN card - Look for "INCOME TAX DEPARTMENT", "Permanent Account Number", 10-char PAN (e.g., ABCDE1234F)
            - voter_id: Voter ID/EPIC card - Look for Election Commission, EPIC number
            - passport: Indian Passport - Look for "Passport", "Republic of India"
            - driving_license: Driving License - Look for DL number, RTO, vehicle classes
            
            **PROPERTY DOCUMENTS:**
            - sale_deed: Registered sale agreement/deed (विक्री करारनामा)
            - gift_deed: Gift deed
            - property_card_7_12: 7/12 extract or property card (सातबारा उतारा)
            - encumbrance_certificate: EC showing property is free from dues
            - property_tax_receipt: Property tax payment receipt
            - mutation_entry: Mutation/transfer entry record (फेरफार)
            - power_of_attorney: Power of Attorney document
            
            **NOCs & CERTIFICATES:**
            - noc_society: Society NOC
            - noc_bank: Bank NOC
            - noc_municipal: Municipal NOC
            
            **OTHER:**
            - bank_statement: Bank statement or passbook
            - utility_bill: Electricity/water bill
            - photograph: Just a photograph
            - unknown: Cannot determine document type
            
            **IMPORTANT INSTRUCTIONS:**
            - Look for KEY INDICATORS like "INCOME TAX", "PAN", "Aadhaar", "UIDAI", specific numbers
            - Even if text quality is poor, look for patterns and keywords
            - For PAN cards: "INCOME TAX DEPARTMENT", "Permanent Account Number", 10-character alphanumeric
            - For Aadhaar: 12-digit number (XXXX XXXX XXXX), "UIDAI", address format
            - Be confident if you see strong indicators, even if other text is unclear
            - Quality issues should not prevent classification if key features are visible
            
            Also assess:
            - Confidence in classification (0-1) - Be GENEROUS with confidence if key indicators present
            - Primary language detected
            - Whether document is readable enough for extraction
            - Any quality issues (blurry, partial, rotated, etc.)
            
            Document text:
            {input_text}
            """
        )
        
        return program(input_text=parsed_text[:10000])  # Increased from 8000 to 10000
    
    def extract_sale_deed(self, parsed_text: str) -> SaleDeedExtraction:
        """
        Extract structured data from sale deed.
        Note: Input text should be in English (translation handled automatically).
        """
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
        """
        Extract structured data from 7/12 extract.
        Note: Input text should be in English (translation handled automatically).
        """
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
        """
        Extract data from Aadhaar card.
        Note: Input text should be in English (translation handled automatically).
        """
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
        """
        Extract data from PAN card.
        Note: Input text should be in English (translation handled automatically).
        """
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
        """
        Extract data from Encumbrance Certificate.
        Note: Input text should be in English (translation handled automatically).
        """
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
    
    def extract_voter_id(self, parsed_text: str) -> VoterIDExtraction:
        """Extract data from Voter ID Card"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=VoterIDExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Voter ID (EPIC) card:
            - Full name exactly as printed
            - EPIC/Voter ID number
            - Father's/Husband's name
            - Address
            - Date of birth
            - Gender
            - Constituency details
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_driving_license(self, parsed_text: str) -> DrivingLicenseExtraction:
        """Extract data from Driving License"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=DrivingLicenseExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Driving License:
            - Full name
            - License number
            - Address
            - Date of birth
            - Issue date
            - Validity date
            - Vehicle classes authorized
            - RTO/Issuing authority
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_passport(self, parsed_text: str) -> PassportExtraction:
        """Extract data from Passport"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=PassportExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Passport:
            - Full name
            - Passport number
            - Nationality
            - Date of birth
            - Place of birth
            - Date of issue
            - Date of expiry
            - Place of issue
            - Father's name
            - Mother's name
            - Address
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_power_of_attorney(self, parsed_text: str) -> PowerOfAttorneyExtraction:
        """Extract data from Power of Attorney"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=PowerOfAttorneyExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Power of Attorney document:
            - Principal (grantor) name
            - Attorney (agent) name
            - Date of execution
            - Registration date and number (if registered)
            - Powers granted (list them)
            - Property description (if property-specific POA)
            - Validity period
            - Whether it's registered
            - Witness names
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_property_tax_receipt(self, parsed_text: str) -> PropertyTaxReceiptExtraction:
        """Extract data from Property Tax Receipt"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=PropertyTaxReceiptExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Property Tax Receipt:
            - Owner name as per records
            - Property ID/Assessment number
            - Property address
            - Tax period (year/quarter)
            - Tax amount paid
            - Payment date
            - Receipt number
            - Municipal corporation/council name
            - Arrears if any
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_noc(self, parsed_text: str) -> NOCExtraction:
        """Extract data from No Objection Certificate"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=NOCExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this No Objection Certificate (NOC):
            - Issuing authority name
            - Type of NOC (society, bank, municipal, etc.)
            - Applicant name
            - Property description
            - Issue date
            - Reference/Certificate number
            - Validity date if applicable
            - Purpose for which NOC is issued
            - Any conditions attached
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_mutation_entry(self, parsed_text: str) -> MutationEntryExtraction:
        """Extract data from Mutation Entry/Ferfar"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=MutationEntryExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract information from this Mutation Entry (Ferfar/फेरफार):
            - Entry/Mutation number
            - Date of entry
            - Previous owner name
            - New owner name
            - Property description
            - Survey number
            - Cause/Reason for mutation (sale, gift, inheritance, etc.)
            - Reference to supporting document
            - Status (approved, pending, etc.)
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def extract_generic_document(self, parsed_text: str) -> GenericDocumentExtraction:
        """Extract key information from any unknown document type"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=GenericDocumentExtraction,
            llm=self.llm,
            prompt_template_str="""
            Extract key information from this document:
            - Document title or heading
            - Issuing authority
            - Date of issue
            - Reference/Serial number
            - Primary person named
            - Other persons mentioned
            - Property details if any
            - Key information as key-value pairs
            - Whether official seal is present
            - Whether signature is present
            
            Document text:
            {input_text}
            """
        )
        return program(input_text=parsed_text)
    
    def analyze_seals_signatures(self, parsed_text: str, doc_type: DocumentType) -> SealSignatureAnalysis:
        """Analyze presence and quality of seals and signatures in a document"""
        program = OpenAIPydanticProgram.from_defaults(
            output_cls=SealSignatureAnalysis,
            llm=self.llm,
            prompt_template_str="""
            Analyze the presence and quality of official seals and signatures in this {doc_type} document.
            
            Look for indicators of:
            1. Official seals (government, notary, registrar, society, bank, etc.)
            2. Stamps (revenue stamps, court fee stamps, etc.)
            3. Signatures (applicant, witness, authority, etc.)
            
            Based on the document type, determine expected seals:
            - sale_deed: Sub-registrar seal, revenue stamps, witness signatures
            - property_card_7_12: Talathi seal/signature, Tehsildar seal
            - encumbrance_certificate: Sub-registrar office seal
            - noc_society: Society seal, secretary signature, chairman signature
            - noc_bank: Bank seal, authorized signatory
            - mutation_entry: Tehsildar/Circle Officer seal
            
            Identify any missing expected elements.
            
            Document text:
            {input_text}
            """
        )
        return program(doc_type=doc_type.value, input_text=parsed_text[:6000])
    
    def detect_documents_in_pdf(
        self,
        pages: List[Dict[str, Any]],
        source_file: str
    ) -> List[Dict[str, Any]]:
        """
        Detect and group multiple documents within a single PDF.
        Handles:
        - Multiple documents of the same type (different persons)
        - Different languages (translates to English)
        - Documents spanning multiple pages
        
        Args:
            pages: List of page dictionaries with 'text' and 'page_number'
            source_file: Original file path
            
        Returns:
            List of detected documents, each with:
            - pages: List of page numbers
            - text: Combined text from all pages (translated to English)
            - original_text: Original text before translation
            - detected_type: DocumentType
            - classification: DocumentClassification
            - language: Detected language info
            - entities: List of entities (persons) in document
            - start_page: First page number
            - end_page: Last page number
        """
        detected_documents = []
        current_group = None
        
        # Max pages per document type - prevents over-merging (e.g. 38 pages into one "deed")
        # Identity docs are 1-2 pages; property docs can be longer
        IDENTITY_DOC_TYPES = {
            DocumentType.AADHAAR_CARD, DocumentType.PAN_CARD, DocumentType.VOTER_ID,
            DocumentType.PASSPORT, DocumentType.DRIVING_LICENSE
        }
        MAX_PAGES_IDENTITY = 2   # PAN, Aadhaar etc. are single page or 2 (front/back)
        MAX_PAGES_PROPERTY = 50  # Sale deed, 7/12 can span many pages
        
        print(f"Analyzing {len(pages)} page(s) for multiple documents...")
        
        for page_idx, page_data in enumerate(pages):
            page_text = page_data["text"] if page_data.get("text") else ""
            page_num = page_data["page_number"]
            text_len = len(page_text.strip()) if page_text else 0
            
            # Only skip truly empty pages (allow short text - identity cards can be small)
            if not page_text or text_len < 5:
                print(f"  Page {page_num}: Empty ({text_len} chars), skipping")
                continue
            
            if text_len < 20:
                print(f"  Page {page_num}: Short text ({text_len} chars) - will use pattern-based classification")
            
            try:
                # For very short text, skip language detection (save API call, use pattern match)
                if text_len >= 50:
                    print(f"  Page {page_num}: Detecting language...")
                    lang_detection = self.detect_language(page_text)
                    print(f"    → Language: {lang_detection.language_name} ({lang_detection.language})")
                    
                    # Translate to English if needed
                    page_text_english = page_text
                    if lang_detection.needs_translation:
                        print(f"    → Translating to English...")
                        page_text_english = self.translate_to_english(page_text, lang_detection.language_name)
                        print(f"    → Translation complete")
                else:
                    # Short text: no translation, use as-is for pattern matching
                    page_text_english = page_text
                    lang_detection = SimpleNamespace(
                        language_name='English', language='en', needs_translation=False,
                        model_dump=lambda: {'language': 'en', 'language_name': 'English'}
                    )
                
                # Classify this page - for short text try pattern-based FIRST to catch PAN/Aadhaar
                print(f"  Page {page_num}: Classifying document type...")
                if text_len < 100:
                    # Short text: pattern-based first (identity cards have key phrases)
                    pattern_type, pattern_confidence = reclassify_by_patterns(page_text_english, DocumentType.UNKNOWN)
                    if pattern_confidence > 0.5:
                        classification = DocumentClassification(
                            detected_type=pattern_type,
                            confidence=pattern_confidence,
                            is_readable=True,
                            quality_issues=["Short text - classified by pattern matching"]
                        )
                        print(f"    → Short page: pattern-based → {pattern_type.value} (conf: {pattern_confidence:.2f})")
                    else:
                        classification = self.classify_document(page_text_english[:10000])
                else:
                    classification = self.classify_document(page_text_english[:10000])
                
                # If classification is UNKNOWN or low confidence, try pattern-based reclassification
                if classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                    pattern_type, pattern_confidence = reclassify_by_patterns(page_text_english, classification.detected_type)
                    if pattern_confidence > 0.5:  # Pattern found with good confidence
                        print(f"    → LLM classified as: {classification.detected_type.value} (conf: {classification.confidence:.2f})")
                        print(f"    → Pattern-based reclassification: {pattern_type.value} (conf: {pattern_confidence:.2f})")
                        # Use pattern-based classification
                        classification.detected_type = pattern_type
                        classification.confidence = max(classification.confidence, pattern_confidence)
                
                print(f"    → Type: {classification.detected_type.value} (confidence: {classification.confidence:.2f})")
                
                # Detect entities to help separate documents of same type (skip for very short text)
                entities = []
                if classification.detected_type != DocumentType.UNKNOWN and text_len >= 50:
                    print(f"  Page {page_num}: Detecting entities (persons/organizations)...")
                    entities = self.detect_entities_in_document(page_text_english[:6000], classification.detected_type)
                    if entities:
                        entity_names = [e.name for e in entities[:3]]  # Show first 3
                        print(f"    → Entities: {', '.join(entity_names)}")
                
                # Determine primary entity (for grouping)
                primary_entity = None
                if entities:
                    # Prefer buyer/seller/owner/applicant roles
                    for entity in entities:
                        if entity.role and entity.role.lower() in ['buyer', 'seller', 'owner', 'applicant']:
                            primary_entity = entity.name
                            break
                    if not primary_entity:
                        primary_entity = entities[0].name  # Use first entity
                
                # Check if current group has reached MAX PAGES for its document type (prevents 38 pages → 1 deed)
                doc_type = classification.detected_type
                at_page_limit = False
                if current_group is not None:
                    current_page_count = len(current_group["pages"])
                    current_type = current_group["detected_type"]
                    max_for_current = MAX_PAGES_IDENTITY if current_type in IDENTITY_DOC_TYPES else MAX_PAGES_PROPERTY
                    at_page_limit = (current_page_count >= max_for_current)
                
                if at_page_limit:
                    # Force new document - we've hit max pages for this type
                    detected_documents.append(current_group)
                    print(f"    → Completed {current_group['detected_type'].value} (page limit {max_for_current} reached, pages {current_group['start_page']}-{current_group['end_page']})")
                    current_group = None
                
                # Check if this page continues the current document group
                # Accept even low confidence (0.2) but respect page limits above
                if (current_group is not None and 
                    current_group["detected_type"] == classification.detected_type and
                    classification.detected_type != DocumentType.UNKNOWN and
                    classification.confidence > 0.2 and
                    not at_page_limit):
                    
                    # Check if same entity (for same document type)
                    current_entity = current_group.get("primary_entity")
                    if primary_entity and current_entity:
                        # If entities match, continue group
                        if primary_entity.lower() == current_entity.lower():
                            current_group["pages"].append(page_num)
                            current_group["text"] += f"\n\n--- Page {page_num} ---\n\n" + page_text_english
                            current_group["original_text"] += f"\n\n--- Page {page_num} ---\n\n" + page_text
                            current_group["end_page"] = page_num
                            current_group["classification"] = classification
                            current_group["entities"].extend(entities)
                            print(f"    → Continues {classification.detected_type.value} for {primary_entity} (pages {current_group['start_page']}-{page_num})")
                        else:
                            # Different entity, start new document
                            detected_documents.append(current_group)
                            print(f"    → Completed {current_group['detected_type'].value} for {current_entity} (pages {current_group['start_page']}-{current_group['end_page']})")
                            current_group = None
                    else:
                        # No entity info, continue group if same type (but respect page limit)
                        pages_in_group = len(current_group["pages"])
                        type_max = MAX_PAGES_IDENTITY if current_group["detected_type"] in IDENTITY_DOC_TYPES else MAX_PAGES_PROPERTY
                        if pages_in_group < type_max:
                            current_group["pages"].append(page_num)
                            current_group["text"] += f"\n\n--- Page {page_num} ---\n\n" + page_text_english
                            current_group["original_text"] += f"\n\n--- Page {page_num} ---\n\n" + page_text
                            current_group["end_page"] = page_num
                            current_group["classification"] = classification
                            current_group["entities"].extend(entities)
                            print(f"    → Continues {classification.detected_type.value} (pages {current_group['start_page']}-{page_num})")
                        else:
                            # At limit, start new document
                            detected_documents.append(current_group)
                            print(f"    → Completed {current_group['detected_type'].value} (page limit, pages {current_group['start_page']}-{current_group['end_page']})")
                            current_group = None
                
                # CRITICAL FIX: If current group doesn't match this page, save it before starting new one
                elif current_group is not None:
                    # Save the previous group before starting a new one
                    detected_documents.append(current_group)
                    entity_info = f" for {current_group.get('primary_entity', 'unknown')}" if current_group.get('primary_entity') else ""
                    print(f"    → Completed {current_group['detected_type'].value}{entity_info} (pages {current_group['start_page']}-{current_group['end_page']})")
                    current_group = None
                
                # Start new document group (either no current group or we just saved it)
                if current_group is None:
                    current_group = {
                        "pages": [page_num],
                        "text": page_text_english,
                        "original_text": page_text,
                        "detected_type": classification.detected_type,
                        "classification": classification,
                        "language": lang_detection.model_dump(),
                        "entities": entities,
                        "primary_entity": primary_entity,
                        "start_page": page_num,
                        "end_page": page_num,
                        "source_file": source_file
                    }
                    entity_info = f" for {primary_entity}" if primary_entity else ""
                    print(f"    → New {classification.detected_type.value}{entity_info} detected (page {page_num})")
            
            except Exception as e:
                print(f"  Page {page_num}: Error processing page: {e}")
                continue
        
        # Don't forget the last group
        if current_group is not None:
            detected_documents.append(current_group)
            entity_info = f" for {current_group.get('primary_entity', 'unknown')}" if current_group.get('primary_entity') else ""
            print(f"    → Completed {current_group['detected_type'].value}{entity_info} (pages {current_group['start_page']}-{current_group['end_page']})")
        
        print(f"\n✓ Detected {len(detected_documents)} document(s) in PDF")
        return detected_documents
    
    def check_name_consistency(
        self,
        document_extractions: Dict[str, Any]
    ) -> List[ConsistencyCheckResult]:
        """
        Check name consistency across all documents.
        Compares names from identity documents with names in property documents.
        """
        results = []
        
        # Collect all names from documents
        names_by_doc = {}
        name_roles = {}  # Track role (buyer/seller/owner) for each name
        
        for doc_key, extraction in document_extractions.items():
            if not isinstance(extraction, dict):
                continue
            
            doc_type = doc_key.split('_')[1] if '_' in doc_key else 'unknown'
            
            # Extract names based on document type
            if 'aadhaar' in doc_type.lower():
                if extraction.get('name'):
                    names_by_doc[f"{doc_key}::name"] = extraction['name']
                    name_roles[f"{doc_key}::name"] = "identity_holder"
            
            elif 'pan' in doc_type.lower():
                if extraction.get('name'):
                    names_by_doc[f"{doc_key}::name"] = extraction['name']
                    name_roles[f"{doc_key}::name"] = "identity_holder"
            
            elif 'sale_deed' in doc_type.lower():
                if extraction.get('buyer_name'):
                    names_by_doc[f"{doc_key}::buyer"] = extraction['buyer_name']
                    name_roles[f"{doc_key}::buyer"] = "buyer"
                if extraction.get('seller_name'):
                    names_by_doc[f"{doc_key}::seller"] = extraction['seller_name']
                    name_roles[f"{doc_key}::seller"] = "seller"
            
            elif 'property_card' in doc_type.lower() or '7_12' in doc_type.lower():
                if extraction.get('owner_name'):
                    names_by_doc[f"{doc_key}::owner"] = extraction['owner_name']
                    name_roles[f"{doc_key}::owner"] = "owner"
            
            elif 'mutation' in doc_type.lower():
                if extraction.get('previous_owner'):
                    names_by_doc[f"{doc_key}::prev_owner"] = extraction['previous_owner']
                    name_roles[f"{doc_key}::prev_owner"] = "previous_owner"
                if extraction.get('new_owner'):
                    names_by_doc[f"{doc_key}::new_owner"] = extraction['new_owner']
                    name_roles[f"{doc_key}::new_owner"] = "new_owner"
            
            # Generic name extraction for other documents
            elif extraction.get('name'):
                names_by_doc[f"{doc_key}::name"] = extraction['name']
            elif extraction.get('applicant_name'):
                names_by_doc[f"{doc_key}::applicant"] = extraction['applicant_name']
            elif extraction.get('owner_name'):
                names_by_doc[f"{doc_key}::owner"] = extraction['owner_name']
        
        # Compare identity document names with property document names
        identity_names = {k: v for k, v in names_by_doc.items() 
                        if 'aadhaar' in k.lower() or 'pan' in k.lower()}
        property_names = {k: v for k, v in names_by_doc.items() 
                         if k not in identity_names}
        
        # Check each identity name against property document names
        for id_key, id_name in identity_names.items():
            for prop_key, prop_name in property_names.items():
                similarity = calculate_name_similarity(id_name, prop_name)
                
                is_consistent = similarity >= 0.75  # 75% threshold
                
                result = ConsistencyCheckResult(
                    check_type=ConsistencyCheckType.NAME_MATCH.value,
                    documents_involved=[id_key.split('::')[0], prop_key.split('::')[0]],
                    field_name="name",
                    values_compared={id_key: id_name, prop_key: prop_name},
                    is_consistent=is_consistent,
                    similarity_score=similarity,
                    issue_description=None if is_consistent else f"Name mismatch: '{id_name}' vs '{prop_name}' (similarity: {similarity:.2%})",
                    severity=None if is_consistent else (IssueSeverity.CRITICAL if similarity < 0.5 else IssueSeverity.HIGH)
                )
                results.append(result)
        
        return results
    
    def check_property_consistency(
        self,
        document_extractions: Dict[str, Any]
    ) -> List[ConsistencyCheckResult]:
        """
        Check property details consistency across documents.
        Compares survey numbers, property descriptions, addresses.
        """
        results = []
        
        # Collect property details
        survey_numbers = {}
        property_descriptions = {}
        
        for doc_key, extraction in document_extractions.items():
            if not isinstance(extraction, dict):
                continue
            
            if extraction.get('survey_number'):
                survey_numbers[doc_key] = extraction['survey_number']
            
            if extraction.get('property_description'):
                property_descriptions[doc_key] = extraction['property_description']
            elif extraction.get('property_address'):
                property_descriptions[doc_key] = extraction['property_address']
        
        # Compare survey numbers
        survey_keys = list(survey_numbers.keys())
        for i in range(len(survey_keys)):
            for j in range(i + 1, len(survey_keys)):
                key1, key2 = survey_keys[i], survey_keys[j]
                sn1 = extract_numeric_part(survey_numbers[key1])
                sn2 = extract_numeric_part(survey_numbers[key2])
                
                is_consistent = sn1 == sn2 if sn1 and sn2 else False
                similarity = 1.0 if is_consistent else 0.0
                
                if sn1 and sn2:
                    result = ConsistencyCheckResult(
                        check_type=ConsistencyCheckType.SURVEY_NUMBER_MATCH.value,
                        documents_involved=[key1, key2],
                        field_name="survey_number",
                        values_compared={key1: survey_numbers[key1], key2: survey_numbers[key2]},
                        is_consistent=is_consistent,
                        similarity_score=similarity,
                        issue_description=None if is_consistent else f"Survey number mismatch: '{survey_numbers[key1]}' vs '{survey_numbers[key2]}'",
                        severity=None if is_consistent else IssueSeverity.CRITICAL
                    )
                    results.append(result)
        
        # Compare property descriptions
        desc_keys = list(property_descriptions.keys())
        for i in range(len(desc_keys)):
            for j in range(i + 1, len(desc_keys)):
                key1, key2 = desc_keys[i], desc_keys[j]
                similarity = calculate_address_similarity(
                    property_descriptions[key1], 
                    property_descriptions[key2]
                )
                
                is_consistent = similarity >= 0.6  # 60% threshold for addresses
                
                result = ConsistencyCheckResult(
                    check_type=ConsistencyCheckType.PROPERTY_DETAILS.value,
                    documents_involved=[key1, key2],
                    field_name="property_description",
                    values_compared={
                        key1: property_descriptions[key1][:200],
                        key2: property_descriptions[key2][:200]
                    },
                    is_consistent=is_consistent,
                    similarity_score=similarity,
                    issue_description=None if is_consistent else f"Property description mismatch (similarity: {similarity:.2%})",
                    severity=None if is_consistent else IssueSeverity.HIGH
                )
                results.append(result)
        
        return results
    
    def check_buyer_seller_chain(
        self,
        document_extractions: Dict[str, Any]
    ) -> List[ConsistencyCheckResult]:
        """
        Check buyer-seller ownership chain.
        Seller in sale deed should match owner in 7/12 extract.
        """
        results = []
        
        # Get seller names from sale deeds
        sellers = {}
        for doc_key, extraction in document_extractions.items():
            if isinstance(extraction, dict) and 'sale_deed' in doc_key.lower():
                if extraction.get('seller_name'):
                    sellers[doc_key] = extraction['seller_name']
        
        # Get owner names from property cards
        owners = {}
        for doc_key, extraction in document_extractions.items():
            if isinstance(extraction, dict) and ('property_card' in doc_key.lower() or '7_12' in doc_key.lower()):
                if extraction.get('owner_name'):
                    owners[doc_key] = extraction['owner_name']
        
        # Check if seller matches owner
        for seller_key, seller_name in sellers.items():
            for owner_key, owner_name in owners.items():
                similarity = calculate_name_similarity(seller_name, owner_name)
                is_consistent = similarity >= 0.75
                
                result = ConsistencyCheckResult(
                    check_type=ConsistencyCheckType.BUYER_SELLER_CHAIN.value,
                    documents_involved=[seller_key, owner_key],
                    field_name="seller_owner_match",
                    values_compared={"seller": seller_name, "owner": owner_name},
                    is_consistent=is_consistent,
                    similarity_score=similarity,
                    issue_description=None if is_consistent else f"Seller in sale deed ('{seller_name}') does not match owner in property card ('{owner_name}')",
                    severity=None if is_consistent else IssueSeverity.CRITICAL
                )
                results.append(result)
        
        return results
    
    def perform_all_consistency_checks(
        self,
        document_extractions: Dict[str, Any]
    ) -> Tuple[List[ConsistencyCheckResult], float, float]:
        """
        Perform all consistency checks and return aggregated results.
        
        Returns:
            Tuple of (all_results, name_consistency_score, property_consistency_score)
        """
        all_results = []
        
        # Name consistency
        name_results = self.check_name_consistency(document_extractions)
        all_results.extend(name_results)
        
        # Property consistency
        property_results = self.check_property_consistency(document_extractions)
        all_results.extend(property_results)
        
        # Buyer-seller chain
        chain_results = self.check_buyer_seller_chain(document_extractions)
        all_results.extend(chain_results)
        
        # Calculate aggregate scores
        name_scores = [r.similarity_score for r in name_results if r.similarity_score > 0]
        property_scores = [r.similarity_score for r in property_results if r.similarity_score > 0]
        
        name_consistency_score = sum(name_scores) / len(name_scores) if name_scores else 0.0
        property_consistency_score = sum(property_scores) / len(property_scores) if property_scores else 0.0
        
        return all_results, name_consistency_score, property_consistency_score
    
    def build_person_profiles(
        self,
        document_extractions: Dict[str, Any]
    ) -> List[PersonProfile]:
        """
        Build aggregated person profiles from all documents.
        Groups information by role (buyer, seller, owner).
        """
        profiles = {}  # role -> accumulated data
        
        for doc_key, extraction in document_extractions.items():
            if not isinstance(extraction, dict):
                continue
            
            doc_type = doc_key.lower()
            
            # Identify and accumulate data by role
            if 'sale_deed' in doc_type:
                # Buyer profile
                if extraction.get('buyer_name'):
                    if 'buyer' not in profiles:
                        profiles['buyer'] = {'names': {}, 'ids': {}, 'addresses': {}}
                    profiles['buyer']['names'][doc_key] = extraction['buyer_name']
                
                # Seller profile
                if extraction.get('seller_name'):
                    if 'seller' not in profiles:
                        profiles['seller'] = {'names': {}, 'ids': {}, 'addresses': {}}
                    profiles['seller']['names'][doc_key] = extraction['seller_name']
            
            elif 'property_card' in doc_type or '7_12' in doc_type:
                if extraction.get('owner_name'):
                    if 'owner' not in profiles:
                        profiles['owner'] = {'names': {}, 'ids': {}, 'addresses': {}}
                    profiles['owner']['names'][doc_key] = extraction['owner_name']
            
            elif 'aadhaar' in doc_type:
                # Try to match to buyer based on context (default to buyer for identity docs)
                role = 'buyer'  # Default - could be enhanced with smarter matching
                if role not in profiles:
                    profiles[role] = {'names': {}, 'ids': {}, 'addresses': {}}
                if extraction.get('name'):
                    profiles[role]['names'][doc_key] = extraction['name']
                if extraction.get('aadhaar_number'):
                    profiles[role]['ids']['aadhaar'] = extraction['aadhaar_number']
                if extraction.get('address'):
                    profiles[role]['addresses'][doc_key] = extraction['address']
            
            elif 'pan' in doc_type:
                role = 'buyer'  # Default
                if role not in profiles:
                    profiles[role] = {'names': {}, 'ids': {}, 'addresses': {}}
                if extraction.get('name'):
                    profiles[role]['names'][doc_key] = extraction['name']
                if extraction.get('pan_number'):
                    profiles[role]['ids']['pan'] = extraction['pan_number']
        
        # Build PersonProfile objects
        result_profiles = []
        for role, data in profiles.items():
            names = data.get('names', {})
            addresses = data.get('addresses', {})
            
            # Determine canonical name (most common or first)
            name_values = list(names.values())
            canonical_name = name_values[0] if name_values else "Unknown"
            
            # Calculate name consistency
            name_similarity_scores = []
            name_list = list(names.values())
            for i in range(len(name_list)):
                for j in range(i + 1, len(name_list)):
                    name_similarity_scores.append(
                        calculate_name_similarity(name_list[i], name_list[j])
                    )
            name_consistency = sum(name_similarity_scores) / len(name_similarity_scores) if name_similarity_scores else 1.0
            
            # Calculate address consistency
            addr_similarity_scores = []
            addr_list = list(addresses.values())
            for i in range(len(addr_list)):
                for j in range(i + 1, len(addr_list)):
                    addr_similarity_scores.append(
                        calculate_address_similarity(addr_list[i], addr_list[j])
                    )
            addr_consistency = sum(addr_similarity_scores) / len(addr_similarity_scores) if addr_similarity_scores else 1.0
            
            profile = PersonProfile(
                role=role,
                names_found=names,
                canonical_name=canonical_name,
                name_consistency_score=name_consistency,
                id_documents=data.get('ids', {}),
                addresses_found=addresses,
                address_consistency_score=addr_consistency
            )
            result_profiles.append(profile)
        
        return result_profiles
    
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
    
    def verify_documents_only(
        self,
        documents: List[str]  # List of file paths (PDFs or images)
    ) -> EkakshVerificationResult:
        """
        Main verification method - processes documents WITHOUT form data.
        Handles PDFs that may contain multiple documents AND image files.
        Analyzes documents, checks consistency among them, and generates comprehensive result.
        
        Supports:
        - PDF files (may contain multiple documents)
        - Image files: JPG, JPEG, PNG, TIFF, TIF, BMP, GIF, WebP
        
        Args:
            documents: List of file paths to documents
            
        Returns:
            EkakshVerificationResult with complete verification details including:
            - Document presence analysis
            - Cross-document consistency checks
            - Person profiles aggregated from documents
            - Seal and signature analysis
            - What's good, missing, and wrong
        """
        import time
        start_time = time.time()
        
        document_extractions = {}
        document_classifications = {}
        file_paths = {}  # Track original file paths
        seal_analyses = []  # Seal and signature analysis results
        doc_counter = 0
        total_files = len(documents)
        
        print(f"\n{'='*70}")
        print("EKAKSH V3 - COMPREHENSIVE DOCUMENT VERIFICATION")
        print(f"{'='*70}")
        print(f"Processing {total_files} file(s)...")
        print(f"Supported formats: PDF, {', '.join(ext.upper() for ext in SUPPORTED_IMAGE_EXTENSIONS)}")
        print()
        
        # Process each file
        for file_idx, file_path in enumerate(documents):
            file_name = os.path.basename(file_path)
            file_type = get_file_type(file_path)
            
            print(f"\n{'='*70}")
            print(f"Processing File {file_idx+1}/{total_files}: {file_name} ({file_type.upper()})")
            print(f"{'='*70}")
            
            if file_type == 'unsupported':
                print(f"⚠ Unsupported file type: {file_path}")
                print(f"  Supported extensions: {SUPPORTED_EXTENSIONS}")
                continue
            
            try:
                if file_type == 'pdf':
                    # NEW STRATEGY: Parse entire PDF first, then detect boundaries
                    # Step 1: Parse complete document with maximum quality
                    parsed_data = self.parse_document_complete(file_path)
                    
                    # Save parsed text with page numbers to file
                    # parsed_text_file = save_parsed_text_with_pages(parsed_data, file_path)
                    # if parsed_text_file:
                    #     print(f"\n  ✓ Parsed text saved to: {os.path.basename(parsed_text_file)}")
                    
                    # Step 2: Detect document boundaries within parsed text
                    boundaries = self.detect_document_boundaries(parsed_data)
                    
                    if not boundaries.boundaries:
                        print(f"⚠ No document boundaries detected in {file_name}")
                        doc_key = f"doc_{doc_counter+1}_{file_name}"
                        document_classifications[doc_key] = DocumentClassification(
                            detected_type=DocumentType.UNKNOWN,
                            confidence=0.0,
                            is_readable=False,
                            quality_issues=["No document boundaries detected"]
                        )
                        document_extractions[doc_key] = {"error": "No boundaries detected"}
                        file_paths[doc_key] = file_path
                        doc_counter += 1
                        continue
                    
                    # Step 3: Extract text for each detected document segment
                    print(f"\n{'='*70}")
                    print(f"PHASE 3: EXTRACTING DOCUMENTS FROM BOUNDARIES")
                    print(f"{'='*70}")
                    
                    for doc_idx, boundary in enumerate(boundaries.boundaries):
                        doc_counter += 1
                        doc_type = boundary.detected_type
                        pages_info = f"pages_{boundary.start_page}-{boundary.end_page}"
                        
                        # Extract text for this segment from parsed pages
                        segment_pages = parsed_data["pages"][boundary.start_page - 1:boundary.end_page]
                        segment_text = "\n\n".join([page["text"] for page in segment_pages])
                        
                        # Create unique key for this document
                        doc_key = f"doc_{doc_counter}_{doc_type.value}_{pages_info}"
                        
                        print(f"\n  Processing segment {doc_idx+1}/{len(boundaries.boundaries)}: {doc_type.value} ({pages_info})")
                        print(f"    → Confidence: {boundary.confidence:.2f}")
                        if boundary.key_indicators:
                            print(f"    → Indicators: {', '.join(boundary.key_indicators[:3])}")
                        
                        # Classify this segment (verify/reclassify if needed)
                        if doc_type == DocumentType.UNKNOWN or boundary.confidence < 0.5:
                            print(f"    → Re-classifying (low confidence)...")
                            classification = self.classify_document(segment_text[:10000])
                            
                            # Pattern-based fallback: always run to catch PAN/Aadhaar that LLM may miss
                            pattern_type, pattern_confidence = reclassify_by_patterns(segment_text, classification.detected_type)
                            if pattern_confidence > 0.5:
                                # Prefer pattern result for identity docs (PAN, Aadhaar) - LLM often mislabels when deed text is mixed in
                                if pattern_type in (DocumentType.PAN_CARD, DocumentType.AADHAAR_CARD) and pattern_confidence >= 0.7:
                                    classification.detected_type = pattern_type
                                    classification.confidence = max(classification.confidence, pattern_confidence)
                                    print(f"    → Pattern override: {pattern_type.value} (conf: {pattern_confidence:.2f}) - identity doc")
                                elif classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                                    classification.detected_type = pattern_type
                                    classification.confidence = max(classification.confidence, pattern_confidence)
                            
                            doc_type = classification.detected_type
                            print(f"    → Re-classified as: {doc_type.value} (conf: {classification.confidence:.2f})")
                        else:
                            # Use boundary detection result (trust pattern-based PAN/Aadhaar)
                            classification = DocumentClassification(
                                detected_type=doc_type,
                                confidence=boundary.confidence,
                                is_readable=True,
                                quality_issues=None
                            )
                        
                        # Store classification
                        document_classifications[doc_key] = classification
                        file_paths[doc_key] = f"{file_path} ({pages_info})"
                        
                        # Create doc_data structure for extraction
                        doc_data = {
                            "text": segment_text,
                            "pages": list(range(boundary.start_page, boundary.end_page + 1)),
                            "language": {"language": "en", "language_name": "English"},
                            "entities": [],
                            "primary_entity": None,
                            "start_page": boundary.start_page,
                            "end_page": boundary.end_page
                        }
                        
                        # Extract data and analyze
                        extraction, seal_analysis = self._extract_and_analyze_document(
                            doc_type, segment_text, doc_data
                        )
                        document_extractions[doc_key] = extraction
                        if seal_analysis:
                            seal_analyses.append(seal_analysis)
                    
                    print(f"{'='*70}\n")
                
                else:  # Image file
                    doc_counter += 1
                    print(f"  Parsing image...")
                    
                    # Parse image
                    doc_text = self.parse_image(file_path)
                    
                    # Save parsed text for image (single page)
                    if doc_text and len(doc_text.strip()) >= 20:
                        image_parsed_data = {
                            "pages": [{
                                "page_number": 1,
                                "text": doc_text,
                                "char_count": len(doc_text),
                                "word_count": len(doc_text.split()),
                                "quality_score": self._assess_text_quality(doc_text)
                            }],
                            "full_text": doc_text,
                            "total_pages": 1,
                            "quality_score": self._assess_text_quality(doc_text)
                        }
                        # parsed_text_file = save_parsed_text_with_pages(image_parsed_data, file_path)
                        # if parsed_text_file:
                        #     print(f"  ✓ Parsed text saved to: {os.path.basename(parsed_text_file)}")
                    
                    if not doc_text or len(doc_text.strip()) < 20:
                        print(f"⚠ Could not extract text from image {file_name}")
                        doc_key = f"doc_{doc_counter}_{file_name}"
                        document_classifications[doc_key] = DocumentClassification(
                            detected_type=DocumentType.UNKNOWN,
                            confidence=0.0,
                            is_readable=False,
                            quality_issues=["Could not extract text from image"]
                        )
                        document_extractions[doc_key] = {"error": "Text extraction failed"}
                        file_paths[doc_key] = file_path
                        continue
                    
                    # Detect language and translate if needed
                    print(f"  Detecting language...")
                    lang_detection = self.detect_language(doc_text)
                    
                    if lang_detection.needs_translation:
                        print(f"  Translating from {lang_detection.language_name}...")
                        doc_text = self.translate_to_english(doc_text, lang_detection.language_name)
                    
                    # Classify document
                    print(f"  Classifying document...")
                    classification = self.classify_document(doc_text)
                    
                    # If classification is UNKNOWN or low confidence, try pattern-based reclassification
                    if classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                        pattern_type, pattern_confidence = reclassify_by_patterns(doc_text, classification.detected_type)
                        if pattern_confidence > 0.5:
                            print(f"    → LLM classified as: {classification.detected_type.value} (conf: {classification.confidence:.2f})")
                            print(f"    → Pattern-based reclassification: {pattern_type.value} (conf: {pattern_confidence:.2f})")
                            classification.detected_type = pattern_type
                            classification.confidence = max(classification.confidence, pattern_confidence)
                    
                    doc_type = classification.detected_type
                    print(f"    → Type: {doc_type.value} (confidence: {classification.confidence:.2f})")
                    
                    doc_key = f"doc_{doc_counter}_{doc_type.value}_{file_name}"
                    document_classifications[doc_key] = classification
                    file_paths[doc_key] = file_path
                    
                    # Create doc_data for extraction
                    doc_data = {
                        "text": doc_text,
                        "pages": [1],
                        "language": lang_detection.model_dump(),
                        "entities": [],
                        "primary_entity": None
                    }
                    
                    # Extract data and analyze
                    extraction, seal_analysis = self._extract_and_analyze_document(
                        doc_type, doc_text, doc_data
                    )
                    document_extractions[doc_key] = extraction
                    if seal_analysis:
                        seal_analyses.append(seal_analysis)
                
            except Exception as e:
                print(f"✗ Error processing {file_name}: {e}")
                doc_counter += 1
                doc_key = f"doc_{doc_counter}_{file_name}_error"
                document_classifications[doc_key] = DocumentClassification(
                    detected_type=DocumentType.UNKNOWN,
                    confidence=0.0,
                    is_readable=False,
                    quality_issues=[f"Processing error: {str(e)}"]
                )
                document_extractions[doc_key] = {"error": str(e)}
                file_paths[doc_key] = file_path
        
        # ================================================================
        # PHASE 2: ANALYSIS
        # ================================================================
        
        print(f"\n{'='*70}")
        print("PHASE 2: ANALYSIS")
        print(f"{'='*70}")
        
        # Analyze document presence
        print("\n[1/5] Analyzing document presence...")
        document_presence = self.analyze_document_presence(
            document_classifications=document_classifications,
            document_extractions=document_extractions
        )
        
        # Detailed presence analysis
        presence_details, missing_critical, missing_important, missing_recommended = \
            self.analyze_document_presence_detailed(
                document_classifications=document_classifications,
                document_extractions=document_extractions
            )
        
        print(f"  → Documents present: {len([d for d in presence_details if d.is_present])}")
        print(f"  → Missing critical: {len(missing_critical)}")
        print(f"  → Missing important: {len(missing_important)}")
        
        # Perform consistency checks
        print("\n[2/5] Checking cross-document consistency...")
        consistency_results, name_consistency_score, property_consistency_score = \
            self.perform_all_consistency_checks(document_extractions)
        
        print(f"  → Name consistency: {name_consistency_score:.2%}")
        print(f"  → Property consistency: {property_consistency_score:.2%}")
        print(f"  → Total checks performed: {len(consistency_results)}")
        
        # Build person profiles
        print("\n[3/5] Building person profiles...")
        person_profiles = self.build_person_profiles(document_extractions)
        print(f"  → Profiles built: {len(person_profiles)}")
        for profile in person_profiles:
            print(f"    • {profile.role}: {profile.canonical_name} (name consistency: {profile.name_consistency_score:.2%})")
        
        # Summarize seal analysis
        print("\n[4/5] Summarizing seal/signature analysis...")
        print(f"  → Documents analyzed: {len(seal_analyses)}")
        
        # Generate final result
        print("\n[5/5] Generating verification result...")
        result = self.validate_consistency_and_generate_result(
            document_extractions=document_extractions,
            document_classifications=document_classifications,
            document_presence=document_presence,
            file_paths=file_paths,
            consistency_results=consistency_results,
            person_profiles=person_profiles,
            presence_details=presence_details,
            missing_critical=missing_critical,
            missing_important=missing_important,
            missing_recommended=missing_recommended,
            seal_analyses=seal_analyses,
            name_consistency_score=name_consistency_score,
            property_consistency_score=property_consistency_score
        )
        
        # Update processing metadata
        result.processing_time_ms = int((time.time() - start_time) * 1000)
        result.models_used = ["llama-parse", self.openai_model]
        result.total_documents_processed = doc_counter
        result.total_files_processed = total_files
        
        return result
    
    def _extract_and_analyze_document(
        self,
        doc_type: DocumentType,
        doc_text: str,
        doc_data: Dict[str, Any]
    ) -> Tuple[Dict[str, Any], Optional[SealSignatureAnalysis]]:
        """
        Extract data from a document and perform seal/signature analysis.
        
        Args:
            doc_type: Detected document type
            doc_text: Document text (translated to English)
            doc_data: Document metadata (pages, language, entities, etc.)
            
        Returns:
            Tuple of (extraction_dict, seal_analysis)
        """
        extraction = None
        seal_analysis = None
        
        print(f"    Extracting data...")
        
        try:
            # Extract based on document type
            if doc_type == DocumentType.SALE_DEED:
                extraction = self.extract_sale_deed(doc_text)
            elif doc_type == DocumentType.GIFT_DEED:
                extraction = self.extract_sale_deed(doc_text)  # Similar structure
            elif doc_type == DocumentType.PROPERTY_CARD_7_12:
                extraction = self.extract_property_card_712(doc_text)
            elif doc_type == DocumentType.AADHAAR_CARD:
                extraction = self.extract_aadhaar(doc_text)
            elif doc_type == DocumentType.PAN_CARD:
                extraction = self.extract_pan(doc_text)
            elif doc_type == DocumentType.ENCUMBRANCE_CERTIFICATE:
                extraction = self.extract_encumbrance_certificate(doc_text)
            elif doc_type == DocumentType.VOTER_ID:
                extraction = self.extract_voter_id(doc_text)
            elif doc_type == DocumentType.DRIVING_LICENSE:
                extraction = self.extract_driving_license(doc_text)
            elif doc_type == DocumentType.PASSPORT:
                extraction = self.extract_passport(doc_text)
            elif doc_type == DocumentType.POWER_OF_ATTORNEY:
                extraction = self.extract_power_of_attorney(doc_text)
            elif doc_type == DocumentType.PROPERTY_TAX_RECEIPT:
                extraction = self.extract_property_tax_receipt(doc_text)
            elif doc_type in [DocumentType.NOC_SOCIETY, DocumentType.NOC_BANK, DocumentType.NOC_MUNICIPAL]:
                extraction = self.extract_noc(doc_text)
            elif doc_type == DocumentType.MUTATION_ENTRY:
                extraction = self.extract_mutation_entry(doc_text)
            else:
                extraction = self.extract_generic_document(doc_text)
            
            # Convert to dict
            if hasattr(extraction, 'model_dump'):
                extraction_dict = extraction.model_dump()
            else:
                extraction_dict = extraction if isinstance(extraction, dict) else {"raw_text": doc_text[:2000]}
            
            # Add metadata
            extraction_dict["source_pages"] = doc_data.get("pages", [])
            extraction_dict["language"] = doc_data.get("language", {})
            
            if doc_data.get("entities"):
                extraction_dict["entities"] = [
                    {"name": e.name, "role": e.role, "type": e.entity_type} 
                    for e in doc_data["entities"]
                ] if hasattr(doc_data["entities"][0], 'name') else doc_data["entities"]
            
            if doc_data.get("primary_entity"):
                extraction_dict["primary_entity"] = doc_data["primary_entity"]
            
            print(f"    ✓ Extraction complete")
            
            # Analyze seals and signatures for relevant document types
            relevant_for_seal = [
                DocumentType.SALE_DEED, DocumentType.GIFT_DEED, DocumentType.PROPERTY_CARD_7_12,
                DocumentType.ENCUMBRANCE_CERTIFICATE, DocumentType.NOC_SOCIETY, DocumentType.NOC_BANK,
                DocumentType.MUTATION_ENTRY, DocumentType.POWER_OF_ATTORNEY
            ]
            
            if doc_type in relevant_for_seal:
                print(f"    Analyzing seals and signatures...")
                try:
                    seal_analysis = self.analyze_seals_signatures(doc_text, doc_type)
                    print(f"    ✓ Seal analysis complete")
                except Exception as se:
                    print(f"    ⚠ Seal analysis error: {se}")
            
            return extraction_dict, seal_analysis
            
        except Exception as e:
            print(f"    ✗ Extraction error: {e}")
            return {
                "error": str(e),
                "raw_text": doc_text[:1000],
                "source_pages": doc_data.get("pages", [])
            }, None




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


def save_parsed_text_with_pages(parsed_data: Dict[str, Any], file_path: str, output_dir: str = ".") -> str:
    """
    Save parsed text data with original page numbers to a text file.
    Simple format: Only text content with page numbers, no metadata.
    
    Args:
        parsed_data: Dictionary from parse_document_complete() containing:
            - pages: List of page dictionaries with text and page_number
        file_path: Original file path (used for naming output file)
        output_dir: Directory to save the text file (default: current directory)
        
    Returns:
        Path to the saved text file
    """
    file_name = os.path.basename(file_path)
    file_base = os.path.splitext(file_name)[0]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_filename = f"parsed_text_{file_base}_{timestamp}.txt"
    output_path = os.path.join(output_dir, output_filename)
    
    pages = parsed_data.get("pages", [])
    
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            # Write only page number and parsed text (no other details)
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
    """Print a comprehensive human-readable summary of verification result"""
    print("\n" + "="*70)
    print("EKAKSH V3 - COMPREHENSIVE VERIFICATION RESULT")
    print("="*70)
    print(f"Verification ID: {result.verification_id}")
    print(f"Timestamp: {result.timestamp}")
    print(f"Processing Time: {result.processing_time_ms}ms")
    print(f"Files Processed: {result.total_files_processed}")
    print(f"Documents Detected: {result.total_documents_processed}")
    print("-"*70)
    
    # Decision with color indication
    decision_emoji = {
        "PASS": "✅",
        "NEEDS_CORRECTION": "⚠️",
        "REJECT": "❌",
        "MANUAL_REVIEW": "🔍"
    }
    emoji = decision_emoji.get(result.decision.value, "")
    print(f"DECISION: {emoji} {result.decision.value}")
    print(f"CONFIDENCE: {result.overall_confidence:.2%}")
    
    # Consistency scores
    if hasattr(result, 'name_consistency_score') and result.name_consistency_score > 0:
        print(f"Name Consistency: {result.name_consistency_score:.2%}")
    if hasattr(result, 'property_consistency_score') and result.property_consistency_score > 0:
        print(f"Property Consistency: {result.property_consistency_score:.2%}")
    
    print("-"*70)
    
    # ================================================================
    # DOCUMENTS PRESENT
    # ================================================================
    if result.documents_present:
        print("\n📋 DOCUMENTS PRESENT:")
        for doc in result.documents_present:
            print(f"  ✓ {doc}")
    
    # ================================================================
    # MISSING DOCUMENTS
    # ================================================================
    has_missing = (result.documents_missing_critical or 
                   result.documents_missing_important or 
                   result.documents_missing_recommended or
                   result.missing_documents)
    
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
        
        # Fallback to old field
        if result.missing_documents and not result.documents_missing_critical:
            for doc in result.missing_documents:
                print(f"  - {doc}")
    
    print("-"*70)
    
    # ================================================================
    # PERSON PROFILES
    # ================================================================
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
    
    # ================================================================
    # CONSISTENCY CHECKS
    # ================================================================
    if result.consistency_checks:
        print("\n🔗 CONSISTENCY CHECKS:")
        consistent_count = sum(1 for c in result.consistency_checks if c.get('is_consistent', False))
        total_count = len(result.consistency_checks)
        print(f"  Passed: {consistent_count}/{total_count}")
        
        # Show failed checks
        failed_checks = [c for c in result.consistency_checks if not c.get('is_consistent', True)]
        if failed_checks:
            print("  Failed checks:")
            for check in failed_checks[:5]:  # Show first 5
                check_type = check.get('check_type', 'unknown')
                severity = check.get('severity', 'MEDIUM')
                desc = check.get('issue_description', 'No description')
                print(f"    [{severity}] {check_type}: {desc}")
    
    # ================================================================
    # WHAT'S GOOD / MISSING / WRONG
    # ================================================================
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
        
        # Group by severity
        if result.issues_by_severity:
            print(f"  Summary: ", end="")
            parts = []
            for sev, count in result.issues_by_severity.items():
                if count > 0:
                    parts.append(f"{count} {sev}")
            print(", ".join(parts))
        
        print()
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
    
   
    documents = [
            r"C:\Users\91626\Downloads\TC_success_002\sale_deed (1).pdf",
               r"C:\Users\91626\Downloads\TC_success_002\pan (1).pdf",
                r"C:\Users\91626\Downloads\TC_success_002\aadhaar (1).pdf",
            r"C:\Users\91626\Downloads\TC_success_002\7_12_extract (1).pdf"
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
    print("  ✓ Seal and signature detection")
    print("  ✓ Missing document identification")
    print("  ✓ Comprehensive reporting")
    print()
    print(f"Processing {len(documents)} file(s)...")
    
    result = engine.verify_documents_only(documents)
    print_result_summary(result)
    save_result_json(result, "verification_results_v3.json")
    
    print(f"\n✓ Verification complete!")
    print(f"  Result ID: {result.verification_id}")
    print(f"  Decision: {result.decision.value}")
    print(f"  Confidence: {result.overall_confidence:.2%}")
    print(f"  Results saved to: verification_results_v3.json")
    