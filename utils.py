"""
Ekaksh - Helper functions for file type, image preprocessing, and name/address matching.
"""

import os
import re
from pathlib import Path
from typing import Optional, Tuple
from difflib import SequenceMatcher

from constants import (
    SUPPORTED_PDF_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
    DocumentType,
)

# Optional: For image preprocessing (improves OCR quality)
try:
    from PIL import Image, ImageEnhance, ImageFilter
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


def preprocess_image_for_ocr(image_path: str, output_path: Optional[str] = None) -> str:
    """
    Preprocess image to improve OCR quality for poor/scanned documents.
    Applies grayscale, contrast enhancement, sharpening, noise reduction.
    """
    if not PIL_AVAILABLE:
        return image_path
    try:
        img = Image.open(image_path)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        img = img.convert('L')
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.5)
        enhancer = ImageEnhance.Sharpness(img)
        img = enhancer.enhance(2.0)
        img = img.filter(ImageFilter.MedianFilter(size=3))
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(1.1)
        if output_path is None:
            import tempfile
            fd, output_path = tempfile.mkstemp(suffix='.png')
            os.close(fd)
        img.save(output_path, 'PNG', quality=100, optimize=False)
        return output_path
    except Exception as e:
        print(f"⚠️ Image preprocessing failed: {e}")
        return image_path


def get_file_type(file_path: str) -> str:
    """Determine file type from extension. Returns: 'pdf', 'image', or 'unsupported'"""
    ext = Path(file_path).suffix.lower()
    if ext in SUPPORTED_PDF_EXTENSIONS:
        return 'pdf'
    elif ext in SUPPORTED_IMAGE_EXTENSIONS:
        return 'image'
    return 'unsupported'


def normalize_name(name: str) -> str:
    """Normalize a name for comparison: lowercase, remove extra spaces, remove common titles."""
    if not name:
        return ""
    name = name.lower().strip()
    titles = [
        r'\bmr\.?\s*', r'\bmrs\.?\s*', r'\bms\.?\s*', r'\bmiss\.?\s*',
        r'\bshri\.?\s*', r'\bsmt\.?\s*', r'\bkumari\.?\s*', r'\bkum\.?\s*',
        r'\bdr\.?\s*', r'\bprof\.?\s*', r'\bsir\.?\s*', r'\blate\.?\s*',
        r'\bs/o\.?\s*', r'\bd/o\.?\s*', r'\bw/o\.?\s*', r'\bc/o\.?\s*',
    ]
    for title in titles:
        name = re.sub(title, '', name, flags=re.IGNORECASE)
    return ' '.join(name.split())


def calculate_name_similarity(name1: str, name2: str) -> float:
    """Calculate similarity between two names. Returns a score between 0 and 1."""
    if not name1 or not name2:
        return 0.0
    n1 = normalize_name(name1)
    n2 = normalize_name(name2)
    if not n1 or not n2:
        return 0.0
    if n1 == n2:
        return 1.0
    base_similarity = SequenceMatcher(None, n1, n2).ratio()
    if n1 in n2 or n2 in n1:
        base_similarity = max(base_similarity, 0.85)
    words1 = set(n1.split())
    words2 = set(n2.split())
    if words1 and words2:
        common_words = words1 & words2
        word_similarity = len(common_words) / max(len(words1), len(words2))
        base_similarity = max(base_similarity, word_similarity)
    return base_similarity


def calculate_address_similarity(addr1: str, addr2: str) -> float:
    """Calculate similarity between two addresses. Returns a score between 0 and 1."""
    if not addr1 or not addr2:
        return 0.0
    a1 = addr1.lower().strip()
    a2 = addr2.lower().strip()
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

    pan_indicators = [
        'INCOME TAX DEPARTMENT', 'INCOME TAX DEPARTMEN',
        'PERMANENT ACCOUNT NUMBER', 'GOVT. OF INDIA', 'INCOME TAX',
    ]
    pan_number_pattern = r'\b[A-Z]{5}[0-9]{4}[A-Z]\b'
    text_no_spaces = re.sub(r'\s+', '', text_upper)
    has_pan_number = bool(re.search(pan_number_pattern, text_upper)) or bool(re.search(r'[A-Z]{5}[0-9]{4}[A-Z]', text_no_spaces))
    if any(indicator in text_upper for indicator in pan_indicators) or has_pan_number:
        score = 0.0
        if 'INCOME TAX' in text_upper:
            score += 0.4
        if 'PERMANENT ACCOUNT NUMBER' in text_upper:
            score += 0.4
        if has_pan_number:
            score += 0.3
        return DocumentType.PAN_CARD, min(score, 0.9)

    aadhaar_indicators = ['UIDAI', 'आधार', 'AADHAAR', 'UNIQUE IDENTIFICATION']
    aadhaar_number_pattern = r'\b\d{4}\s?\d{4}\s?\d{4}\b'
    if any(indicator in text_upper for indicator in aadhaar_indicators) or re.search(aadhaar_number_pattern, text):
        score = 0.0
        if 'UIDAI' in text_upper or 'UNIQUE IDENTIFICATION' in text_upper:
            score += 0.5
        if re.search(aadhaar_number_pattern, text):
            score += 0.3
        return DocumentType.AADHAAR_CARD, min(score, 0.9)

    voter_indicators = ['ELECTION COMMISSION', 'EPIC', 'ELECTOR']
    if any(indicator in text_upper for indicator in voter_indicators):
        return DocumentType.VOTER_ID, 0.7
    passport_indicators = ['PASSPORT', 'REPUBLIC OF INDIA', 'NATIONALITY']
    if any(indicator in text_upper for indicator in passport_indicators):
        return DocumentType.PASSPORT, 0.7
    sale_deed_indicators = ['SALE DEED', 'विक्री', 'करारनामा', 'SUB-REGISTRAR', 'CONSIDERATION AMOUNT']
    if any(indicator in text_upper or indicator in text_lower for indicator in sale_deed_indicators):
        return DocumentType.SALE_DEED, 0.6
    property_card_indicators = ['7/12', 'सातबारा', 'EXTRACT', 'TALUKA', 'SURVEY NUMBER', 'गट नंबर']
    if any(indicator in text_upper or indicator in text_lower for indicator in property_card_indicators):
        return DocumentType.PROPERTY_CARD_7_12, 0.6
    return current_classification, 0.0
