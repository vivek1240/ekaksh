"""Text utilities ported from V3 (normalization, similarity, pattern reclassification)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Tuple

from v4.models.enums import DocumentType


def normalize_name(name: str) -> str:
    if not name:
        return ""
    name = name.lower().strip()
    titles = [
        r"\bmr\.?\s*",
        r"\bmrs\.?\s*",
        r"\bms\.?\s*",
        r"\bmiss\.?\s*",
        r"\bshri\.?\s*",
        r"\bsmt\.?\s*",
        r"\bkumari\.?\s*",
        r"\bkum\.?\s*",
        r"\bdr\.?\s*",
        r"\bprof\.?\s*",
        r"\bs/o\.?\s*",
        r"\bd/o\.?\s*",
        r"\bw/o\.?\s*",
        r"\bc/o\.?\s*",
    ]
    for title in titles:
        name = re.sub(title, "", name, flags=re.IGNORECASE)
    return " ".join(name.split())


def calculate_name_similarity(name1: str, name2: str) -> float:
    if not name1 or not name2:
        return 0.0
    n1 = normalize_name(name1)
    n2 = normalize_name(name2)
    if not n1 or not n2:
        return 0.0
    if n1 == n2:
        return 1.0
    base = SequenceMatcher(None, n1, n2).ratio()
    if n1 in n2 or n2 in n1:
        base = max(base, 0.85)
    words1, words2 = set(n1.split()), set(n2.split())
    if words1 and words2:
        common = words1 & words2
        base = max(base, len(common) / max(len(words1), len(words2)))
    return base


def calculate_address_similarity(addr1: str, addr2: str) -> float:
    if not addr1 or not addr2:
        return 0.0
    a1 = addr1.lower().strip()
    a2 = addr2.lower().strip()
    noise_words = [
        "flat",
        "no",
        "no.",
        "room",
        "floor",
        "wing",
        "building",
        "bldg",
        "road",
        "rd",
        "street",
        "st",
        "lane",
        "near",
        "opp",
        "opposite",
    ]
    for word in noise_words:
        a1 = re.sub(rf"\b{word}\.?\s*", "", a1)
        a2 = re.sub(rf"\b{word}\.?\s*", "", a2)
    return SequenceMatcher(None, " ".join(a1.split()), " ".join(a2.split())).ratio()


def extract_numeric_part(text: str) -> str:
    if not text:
        return ""
    matches = re.findall(r"[\dA-Z]+[-/]?[\dA-Z]*", text.upper())
    return "".join(matches)


def reclassify_by_patterns(
    text: str,
    current_classification: DocumentType,
) -> Tuple[DocumentType, float]:
    if not text:
        return current_classification, 0.0

    text_upper = text.upper()
    text_no_spaces = re.sub(r"\s+", "", text_upper)

    pan_indicators = [
        "INCOME TAX DEPARTMENT",
        "PERMANENT ACCOUNT NUMBER",
        "GOVT. OF INDIA",
        "INCOME TAX",
    ]
    pan_pattern = r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"
    has_pan = bool(re.search(pan_pattern, text_upper)) or bool(
        re.search(r"[A-Z]{5}[0-9]{4}[A-Z]", text_no_spaces)
    )
    if any(i in text_upper for i in pan_indicators) or has_pan:
        return DocumentType.PAN_CARD, 0.9 if has_pan else 0.75

    aadhaar_indicators = ["UIDAI", "आधार", "AADHAAR", "UNIQUE IDENTIFICATION"]
    aadhaar_pattern = r"\b\d{4}\s?\d{4}\s?\d{4}\b"
    if any(i in text_upper for i in aadhaar_indicators) or re.search(aadhaar_pattern, text):
        return DocumentType.AADHAAR_CARD, 0.85

    sale_indicators = ["SALE DEED", "SUB-REGISTRAR", "CONSIDERATION", "विक्री", "करारनामा"]
    if any(i in text_upper for i in sale_indicators):
        return DocumentType.SALE_DEED, 0.65

    seven_indicators = ["7/12", "सातबारा", "SURVEY NUMBER", "TALUKA", "गट नंबर"]
    if any(i in text_upper for i in seven_indicators):
        return DocumentType.PROPERTY_CARD_7_12, 0.65

    return current_classification, 0.0

