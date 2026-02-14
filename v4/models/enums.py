"""Ekaksh V4 — Enumerations for document types, decision statuses, severities, etc.

Ported from V3 constants.py with additions for V4 scoring and recommendation system.
"""

from enum import Enum


# ---------------------------------------------------------------------------
# File format support
# ---------------------------------------------------------------------------

SUPPORTED_PDF_EXTENSIONS = {".pdf"}
SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp", ".gif", ".webp",
}
SUPPORTED_EXTENSIONS = SUPPORTED_PDF_EXTENSIONS | SUPPORTED_IMAGE_EXTENSIONS


# ---------------------------------------------------------------------------
# Core enums
# ---------------------------------------------------------------------------

class DecisionStatus(str, Enum):
    """Final verification decision."""
    PASS = "PASS"
    NEEDS_CORRECTION = "NEEDS_CORRECTION"
    REJECT = "REJECT"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class IssueSeverity(str, Enum):
    """Severity of a rule failure or issue."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RuleStatus(str, Enum):
    """Outcome of evaluating a single rule."""
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL_FAIL = "PARTIAL_FAIL"
    CANNOT_VERIFY = "CANNOT_VERIFY"


class RuleCategory(str, Enum):
    """Category a rule belongs to — drives which score it affects."""
    COMPLETENESS = "completeness"
    ACCURACY = "accuracy"
    CONSISTENCY = "consistency"
    VALIDITY = "validity"


class ExtractionQuality(str, Enum):
    """Quality of text/data extraction from a document."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FixDifficulty(str, Enum):
    """Estimated difficulty for the user to fix a recommendation."""
    EASY = "easy"
    MODERATE = "moderate"
    COMPLEX = "complex"


class DocumentType(str, Enum):
    """Comprehensive document type enumeration.

    Ported from V3 — covers identity, property, NOC, financial, and legal
    document types commonly seen in Indian property transfer workflows.
    """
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


class ConsistencyCheckType(str, Enum):
    """Types of cross-document consistency checks (retained from V3)."""
    NAME_MATCH = "name_match"
    ADDRESS_MATCH = "address_match"
    PROPERTY_DETAILS = "property_details"
    BUYER_SELLER_CHAIN = "buyer_seller_chain"
    DATE_SEQUENCE = "date_sequence"
    AMOUNT_CONSISTENCY = "amount_consistency"
    SEAL_VERIFICATION = "seal_verification"
    SIGNATURE_PRESENCE = "signature_presence"
    SURVEY_NUMBER_MATCH = "survey_number_match"
