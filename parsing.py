"""
Ekaksh - Parsing and document boundary detection.
"""
import os
import re
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from pydantic import ValidationError
from llama_index.program.openai import OpenAIPydanticProgram

from constants import SUPPORTED_EXTENSIONS, DocumentType
from models import DocumentBoundary, DocumentBoundaries
from utils import get_file_type, preprocess_image_for_ocr

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class ParsingMixin:
    """Mixin for document parsing and boundary detection. Requires self.parser, self.llm."""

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
            print(f"    -> Preprocessing image for better OCR...")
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
                    print(f"    [!]  Warning: Could not extract text from document part: {extract_error}")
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
                print(f"  [!]  LlamaParse returned unexpected format for image: {file_name}")
                print(f"     Error: {error_msg}")
                print(f"     -> This may indicate:")
                print(f"        - Image format not fully supported by LlamaParse")
                print(f"        - Image is corrupted or unreadable")
                print(f"        - LlamaParse API issue")
                print(f"     -> Please check image quality and format")
            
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
        print(f"  -> Parsing entire PDF: {file_name}")
        print(f"  -> Strategy: Multi-layer parsing with quality checks")
        print(f"  -> Layer 1: LlamaParse Premium mode")
        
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
            
            print(f"  -> LlamaParse extracted {initial_length:,} chars (quality: {initial_quality:.2f})")
            
            # === QUALITY CHECK ===
            if not parsed_text or len(parsed_text) < 100:
                print(f"  [!]  Parsing produced insufficient text ({len(parsed_text) if parsed_text else 0} chars)")
                print(f"  -> This PDF may be: (1) image-only with poor OCR, (2) encrypted, (3) corrupted")
                print(f"  -> Recommendations:")
                print(f"     - Ensure PDF is not password-protected")
                print(f"     - Try higher DPI scan if source is scanned document")
                print(f"     - Check if PDF contains extractable text layer")
                print(f"     - Install: pip install PyMuPDF (for page counting)")
            elif initial_quality < 0.3:
                print(f"  [!]  Low quality detected ({initial_quality:.2f})")
                print(f"  -> Text may contain OCR errors. Consider:")
                print(f"     - Re-scanning source document at higher DPI (300+ DPI)")
                print(f"     - Ensuring good image quality and contrast")
            else:
                print(f"  [OK] Using: {parse_method} ({len(parsed_text):,} chars)")
            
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
                
                print(f"  -> LlamaParse returned 1 document ({len(full_doc_text):,} chars); splitting into pages...")
                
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
                        print(f"  -> No page separator in text; using PDF page count: {actual_page_count} pages")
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
            print(f"\n  [OK] Parsing Complete!")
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
                quality_icon = "[OK]" if page_info['quality_score'] > 0.6 else "[!]" if page_info['quality_score'] > 0.3 else "[X]"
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
            
            print(f"\n  -> Ready for document boundary detection")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            error_msg = str(e)
            
            # Check for API quota/credit limit errors
            if "exceeded" in error_msg.lower() or "maximum number of credits" in error_msg.lower() or "quota" in error_msg.lower():
                print(f"\n  [!!] LLAMAPARSE API QUOTA EXCEEDED")
                print(f"  {'='*70}")
                print(f"  Error: {error_msg}")
                print(f"\n  -> Your LlamaParse API plan has reached its credit limit.")
                print(f"  -> Solutions:")
                print(f"     1. Upgrade your LlamaParse plan at: https://cloud.llamaindex.ai/")
                print(f"     2. Wait for your quota to reset (usually monthly)")
                print(f"     3. Check your usage dashboard for remaining credits")
                print(f"     4. Consider using a different API key if you have multiple accounts")
                print(f"\n  -> The document cannot be parsed without LlamaParse credits.")
                print(f"  -> Please resolve the quota issue and try again.")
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
                print(f"\n  [!!] LLAMAPARSE AUTHENTICATION ERROR")
                print(f"  {'='*70}")
                print(f"  Error: {error_msg}")
                print(f"\n  -> Your LlamaParse API key is invalid or expired.")
                print(f"  -> Solutions:")
                print(f"     1. Check your API key in .env file")
                print(f"     2. Get a new API key from: https://cloud.llamaindex.ai/")
                print(f"     3. Ensure LLAMA_API_KEY is set correctly")
                print(f"  {'='*70}\n")
                raise
            
            # Other errors
            else:
                print(f"\n  [X] Parsing failed: {error_msg}")
                print(f"  -> Error type: {type(e).__name__}")
                print(f"  -> This may be a temporary API issue or document format problem.")
                raise
    
    def detect_document_boundaries(self, parsed_data: Dict[str, Any]) -> DocumentBoundaries:
        """
        Detect document boundaries within the complete parsed text.
        
        Uses LLM to analyze the full text and identify where different documents
        start and end based on:
        - Document headers/titles
        - Key phrases (e.g., "INCOME TAX DEPARTMENT" -> PAN card)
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
        print(f"  -> Analyzing {total_pages} pages for document boundaries...")
        print(f"  -> Total text length: {len(full_text):,} characters")
        
        # For very long documents, analyze in chunks
        # But first try to detect boundaries using page markers and key phrases
        
        # === STEP 1: Pattern-based boundary detection (fast and reliable) ===
        print(f"  -> Step 1: Pattern-based boundary detection...")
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
            print(f"  -> Pattern detection found {len(detected_boundaries)} document(s)")
            print(f"  -> Step 2: Refining boundaries with LLM...")
            
            # Build page-by-page summary for LLM (enough text so PAN/Aadhaar phrases are visible)
            page_summaries = []
            for page_info in pages[:min(50, len(pages))]:  # Limit to first 50 pages for token efficiency
                page_text = page_info["text"][:800]  # First 800 chars so "INCOME TAX DEPARTMENT" etc. are visible
                page_summaries.append(f"Page {page_info['page_number']}: {page_text[:600]}...")
            
            analysis_text = "\n".join(page_summaries)
        else:
            # No pattern matches - use LLM with full page analysis
            print(f"  -> No pattern matches found, using LLM for full analysis...")
            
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
                print(f"  -> LLM detection was weak, using pattern-detected boundaries...")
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
                            print(f"  -> Merged PAN boundary (pages {b['start_page']}-{b['end_page']}) from pattern - LLM had dropped it")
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
                            print(f"  -> Merged Aadhaar boundary (pages {b['start_page']}-{b['end_page']}) from pattern - LLM had dropped it")
                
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
                    print(f"  -> Post-scan: added PAN boundary for page {page_num} (was missed)")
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
                    print(f"  -> Post-scan: added Aadhaar boundary for page {page_num} (was missed)")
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
            
            print(f"\n  [OK] Boundary Detection Complete!")
            print(f"     Segments Found: {result.total_segments}")
            print(f"     Pages Covered: {result.coverage_pages}/{total_pages}")
            
            for idx, boundary in enumerate(result.boundaries, 1):
                indicators_str = ", ".join(boundary.key_indicators[:3]) if boundary.key_indicators else "none"
                print(f"     [{idx}] {boundary.detected_type.value}: Pages {boundary.start_page}-{boundary.end_page} "
                      f"(conf: {boundary.confidence:.2f}, indicators: {indicators_str})")
            
            print(f"{'='*70}\n")
            
            return result
            
        except ValidationError as ve:
            print(f"  [!]  Boundary detection validation error (incomplete LLM response)")
            print(f"  -> Attempting to repair incomplete response...")
            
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
                print(f"  -> Could not extract raw data: {extract_error}")
            
            # Try to repair from raw data
            if raw_data:
                try:
                    repaired = self._repair_boundary_from_raw(raw_data, total_pages)
                    if repaired:
                        print(f"  [OK] Successfully repaired boundary data!")
                        return repaired
                except Exception as repair_error:
                    print(f"  -> Repair failed: {repair_error}")
            
            # Fallback: use pattern-detected boundaries if available, otherwise single segment
            if detected_boundaries:
                print(f"  -> Using pattern-detected boundaries as fallback...")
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
                print(f"  -> Using fallback: treating entire document as single segment")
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
            print(f"  [X] Boundary detection failed: {e}")
            # Fallback: use pattern-detected boundaries if available
            if detected_boundaries:
                print(f"  -> Using pattern-detected boundaries as fallback...")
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
            print(f"  -> Repair from raw data failed: {e}")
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
        
        print(f"  -> Parsing PDF with LlamaParse (Premium mode)...")
        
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
            
            print(f"  -> Parsed {len(pages)} page(s)")
            print(f"  -> Average quality score: {avg_quality:.2f}")
            
            # Print per-page quality
            for page in pages:
                quality_indicator = "[OK]" if page['quality_score'] > 0.6 else "[!]" if page['quality_score'] > 0.3 else "[X]"
                print(f"     {quality_indicator} Page {page['page_number']}: {page['word_count']} words (quality: {page['quality_score']:.2f})")
            
            return pages
            
        except Exception as e:
            print(f"  [X] Parsing error: {e}")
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
