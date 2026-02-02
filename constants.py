"""
Ekaksh - Enums and constants for document verification.
"""

from enum import Enum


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


# Required documents for property transfer (fast path: 4 docs only; rest later)
REQUIRED_DOCS_PROPERTY_TRANSFER = {
    "critical": [
        DocumentType.SALE_DEED,
        DocumentType.AADHAAR_CARD,
        DocumentType.PAN_CARD,
    ],
    "important": [
        DocumentType.PROPERTY_CARD_7_12,
        # DocumentType.ENCUMBRANCE_CERTIFICATE,  # re-enable later
    ],
    "recommended": [
        # DocumentType.PROPERTY_TAX_RECEIPT,
        # DocumentType.NOC_SOCIETY,
        # DocumentType.MUTATION_ENTRY,
    ]
}
