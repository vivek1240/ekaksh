"""
Ekaksh - Pydantic models for document extraction, classification, and verification results.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from constants import (
    DocumentType,
    IssueSeverity,
    DecisionStatus,
)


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

class RuleCheckResult(BaseModel):
    """Result of a single verification rule check (LLM-based)"""
    rule_name: str = Field(description="Name of the rule being checked")
    rule_description: str = Field(description="What this rule verifies")
    status: str = Field(description="PASS, FAIL, or CANNOT_VERIFY")
    severity: IssueSeverity = Field(description="Severity if failed: CRITICAL, HIGH, MEDIUM, LOW")
    findings: str = Field(description="Detailed explanation of what was found")
    values_compared: Optional[Any] = Field(default=None, description="Values that were compared (dict or list)")
    recommendation: Optional[str] = Field(default=None, description="Specific recommendation if failed")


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
    verification_id: str = Field(description="Unique verification ID")
    timestamp: str = Field(description="Verification timestamp")
    processing_time_ms: int = Field(default=0, description="Total processing time in milliseconds")
    total_documents_processed: int = Field(default=0, description="Total number of documents processed")
    total_files_processed: int = Field(default=0, description="Total number of input files processed")
    decision: DecisionStatus = Field(description="Final decision: PASS, NEEDS_CORRECTION, REJECT, MANUAL_REVIEW")
    overall_confidence: float = Field(description="Overall confidence score 0-1")
    
    # Document presence
    documents_present: List[str] = Field(default=[], description="List of document types that are present")
    documents_missing_critical: List[str] = Field(default=[], description="Critical documents that are missing")
    documents_missing_important: List[str] = Field(default=[], description="Important documents that are missing")
    documents_missing_recommended: List[str] = Field(default=[], description="Recommended documents that are missing")
    
    # Rule-based verification (LLM-determined)
    rule_checks: List[RuleCheckResult] = Field(default=[], description="Results of each verification rule check")
    
    # Person information
    buyer_name: Optional[str] = Field(default=None, description="Identified buyer name")
    seller_name: Optional[str] = Field(default=None, description="Identified seller name")
    property_owner_name: Optional[str] = Field(default=None, description="Property owner from 7/12")
    
    # Legacy fields (for backward compatibility)
    document_presence_details: List[Dict[str, Any]] = Field(default=[], description="Detailed presence info per document type")
    document_results: List[DocumentValidationResult] = Field(default=[], description="Per-document results")
    cross_validation_results: List[CrossValidationResult] = Field(default=[], description="Cross-document validation results")
    missing_documents: List[str] = Field(default=[], description="Required documents that were not provided")
    consistency_checks: List[Dict[str, Any]] = Field(default=[], description="Results of all consistency checks")
    name_consistency_score: float = Field(default=0.0, description="Overall name consistency across documents 0-1")
    property_consistency_score: float = Field(default=0.0, description="Property details consistency 0-1")
    person_profiles: List[Dict[str, Any]] = Field(default=[], description="Aggregated person profiles from documents")
    seal_signature_analysis: List[Dict[str, Any]] = Field(default=[], description="Seal and signature verification results")
    
    # Issues and recommendations
    all_issues: List[ValidationIssue] = Field(default=[], description="All issues found across documents")
    blocking_issues: List[str] = Field(default=[], description="Issue IDs that are blocking")
    issues_by_severity: Dict[str, int] = Field(default={}, description="Count of issues by severity level")
    
    # Summaries
    summary_en: str = Field(default="", description="Summary message in English")
    summary_mr: str = Field(default="", description="Summary message in Marathi")
    summary_hi: str = Field(default="", description="Summary message in Hindi")
    
    # What's good/missing/wrong
    whats_good: List[str] = Field(default=[], description="List of things that passed verification")
    whats_missing: List[str] = Field(default=[], description="List of missing documents/information")
    whats_wrong: List[str] = Field(default=[], description="List of issues/inconsistencies found")
    
    # Metadata
    models_used: List[str] = Field(default=[], description="AI models used in verification")
    reasoning_chain: List[str] = Field(default=[], description="Step-by-step reasoning for audit")
