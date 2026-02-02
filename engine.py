"""
Ekaksh - Main engine composing parsing, classification, extraction, consistency, and validation.
Supports multiple API keys with automatic fallback when quota is exceeded.
"""
import os
import time
import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock, local
from types import SimpleNamespace
from typing import Dict, Any, List, Optional, Tuple, Union

from llama_parse import LlamaParse
from llama_index.llms.openai import OpenAI

from constants import SUPPORTED_IMAGE_EXTENSIONS, SUPPORTED_EXTENSIONS, DocumentType
from models import (
    DocumentClassification,
    DocumentPresenceDetail,
    EkakshVerificationResult,
    SealSignatureAnalysis,
)
from utils import get_file_type, reclassify_by_patterns

from parsing import ParsingMixin
from classification import ClassificationMixin
from extraction import ExtractionMixin
from consistency import ConsistencyMixin
from analysis import AnalysisMixin
from validation import ValidationMixin


class EkakshEngine(
    ParsingMixin,
    ClassificationMixin,
    ExtractionMixin,
    ConsistencyMixin,
    AnalysisMixin,
    ValidationMixin,
):
    """
    Ekaksh V3 Document Verification Engine.
    Composes parsing, classification, extraction, consistency, and validation.
    
    Supports multiple API keys with automatic fallback:
    - If one key runs out of quota, automatically switches to the next
    - Pass keys as comma-separated string or list
    """

    def __init__(
        self, 
        llama_api_key: Union[str, List[str]], 
        openai_api_key: Union[str, List[str]], 
        openai_model: str = "gpt-4o"
    ):
        # === API KEY ROTATION SUPPORT ===
        # Accept single key or list of keys for fallback
        self.llama_api_keys = self._parse_api_keys(llama_api_key)
        self.openai_api_keys = self._parse_api_keys(openai_api_key)
        self.openai_model = openai_model
        
        # Track current key index for rotation
        self._current_llama_key_idx = 0
        self._current_openai_key_idx = 0
        self._key_rotation_lock = Lock()
        
        # For backward compatibility
        self.llama_api_key = self.llama_api_keys[0]
        self.openai_api_key = self.openai_api_keys[0]
        
        print(f"[API Keys] LlamaParse: {len(self.llama_api_keys)} key(s) configured")
        print(f"[API Keys] OpenAI: {len(self.openai_api_keys)} key(s) configured")
        
        # Initialize OpenAI LLM with current key
        self.llm = self._create_openai_llm(self.openai_api_keys[0])
        
        # === LLAMAPARSE OPTIMIZED CONFIGURATION ===
        # Best quality settings for Indian legal/identity documents
        # Store parser config (used to create parsers with different API keys)
        self._parser_system_prompt = (
            "Extract ALL text with maximum accuracy from Indian legal/identity documents. "
            "This document may contain poor-quality embedded images with text. "
            "Extract ALL visible text from images with maximum accuracy. "
            "If text is unclear or partially visible, extract what you can see and mark uncertain parts. "
            "Include: document headers and titles, all names, addresses, dates, identification numbers "
            "(PAN, Aadhaar), property details, survey numbers, seals, signatures, and ALL text in tables and forms. "
            "Preserve exact text and spelling. Preserve all layout and structure. "
            "Handle English and Indian languages (Hindi, Marathi, Tamil, Telugu, Kannada, Gujarati, Bengali)."
        )
        
        # Store default parser (for single-threaded use or fallback)
        self._default_parser = self._create_llama_parser(self.llama_api_keys[0])
        
        # Track processed documents for consistency checking
        self.processed_documents: Dict[str, Dict[str, Any]] = {}
        self.person_profiles: Dict[str, Dict[str, Any]] = {}  # role -> profile data
        
        # Thread-safe counter for document numbering
        self._doc_counter_lock = Lock()
        self._doc_counter = 0
        
        # Thread-local storage for parsers (each thread gets its own parser to avoid asyncio conflicts)
        self._thread_local = local()
        
        # Store parser configuration for creating per-thread parsers
        self._parser_config = {
            'api_key': self.llama_api_keys[0],  # Will be updated on rotation
            'premium_mode': True,
            'system_prompt': self._parser_system_prompt,
            'do_not_unroll_columns': True,
            'high_res_ocr': True,
            'language': 'en',
            'result_type': 'markdown',
            'continuous_mode': True,
            'page_separator': "\n\n---PAGE_BREAK---\n\n",
            'invalidate_cache': True,
            'do_not_cache': True,
        }

    # =========================================================================
    # API KEY ROTATION HELPERS
    # =========================================================================
    
    def _parse_api_keys(self, keys: Union[str, List[str]]) -> List[str]:
        """Parse API keys from string (comma-separated) or list."""
        if isinstance(keys, list):
            return [k.strip() for k in keys if k.strip()]
        elif isinstance(keys, str):
            # Support comma-separated keys in a single string
            if ',' in keys:
                return [k.strip() for k in keys.split(',') if k.strip()]
            return [keys.strip()]
        return [str(keys)]
    
    def _create_openai_llm(self, api_key: str) -> OpenAI:
        """Create OpenAI LLM instance with given API key."""
        return OpenAI(
            model=self.openai_model, 
            api_key=api_key,
            timeout=180.0,  # 3 minutes timeout for large requests
            max_retries=2   # Retry on transient failures
        )
    
    def _create_llama_parser(self, api_key: str) -> LlamaParse:
        """Create LlamaParse instance with given API key."""
        return LlamaParse(
            api_key=api_key,
            premium_mode=True,
            system_prompt=self._parser_system_prompt,
            do_not_unroll_columns=True,
            high_res_ocr=True,
            language='en',
            result_type="markdown",
            continuous_mode=True,
            page_separator="\n\n---PAGE_BREAK---\n\n",
            invalidate_cache=True,
            do_not_cache=True,
        )
    
    def rotate_openai_key(self) -> bool:
        """
        Rotate to next OpenAI API key. Returns True if rotation successful.
        Call this when you get a quota/rate limit error.
        """
        with self._key_rotation_lock:
            if len(self.openai_api_keys) <= 1:
                print("[API Key Rotation] No more OpenAI keys available!")
                return False
            
            self._current_openai_key_idx = (self._current_openai_key_idx + 1) % len(self.openai_api_keys)
            new_key = self.openai_api_keys[self._current_openai_key_idx]
            
            print(f"[API Key Rotation] Switching to OpenAI key #{self._current_openai_key_idx + 1}")
            self.openai_api_key = new_key
            self.llm = self._create_openai_llm(new_key)
            return True
    
    def rotate_llama_key(self) -> bool:
        """
        Rotate to next LlamaParse API key. Returns True if rotation successful.
        Call this when you get a quota/rate limit error.
        """
        with self._key_rotation_lock:
            if len(self.llama_api_keys) <= 1:
                print("[API Key Rotation] No more LlamaParse keys available!")
                return False
            
            self._current_llama_key_idx = (self._current_llama_key_idx + 1) % len(self.llama_api_keys)
            new_key = self.llama_api_keys[self._current_llama_key_idx]
            
            print(f"[API Key Rotation] Switching to LlamaParse key #{self._current_llama_key_idx + 1}")
            self.llama_api_key = new_key
            self._default_parser = self._create_llama_parser(new_key)
            self._parser_config['api_key'] = new_key
            
            # Clear thread-local parsers so they get recreated with new key
            if hasattr(self._thread_local, 'parser'):
                delattr(self._thread_local, 'parser')
            
            return True
    
    def is_quota_error(self, error: Exception) -> bool:
        """Check if an exception is a quota/rate limit error that should trigger key rotation."""
        error_str = str(error).lower()
        quota_indicators = [
            'quota', 'rate limit', 'exceeded', 'insufficient_quota',
            '429', 'too many requests', 'limit exceeded'
        ]
        return any(indicator in error_str for indicator in quota_indicators)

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
                    print(f"    -> Language: {lang_detection.language_name} ({lang_detection.language})")
                    
                    # Translate to English if needed
                    page_text_english = page_text
                    if lang_detection.needs_translation:
                        print(f"    -> Translating to English...")
                        page_text_english = self.translate_to_english(page_text, lang_detection.language_name)
                        print(f"    -> Translation complete")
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
                        print(f"    -> Short page: pattern-based -> {pattern_type.value} (conf: {pattern_confidence:.2f})")
                    else:
                        classification = self.classify_document(page_text_english[:10000])
                else:
                    classification = self.classify_document(page_text_english[:10000])
                
                # If classification is UNKNOWN or low confidence, try pattern-based reclassification
                if classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                    pattern_type, pattern_confidence = reclassify_by_patterns(page_text_english, classification.detected_type)
                    if pattern_confidence > 0.5:  # Pattern found with good confidence
                        print(f"    -> LLM classified as: {classification.detected_type.value} (conf: {classification.confidence:.2f})")
                        print(f"    -> Pattern-based reclassification: {pattern_type.value} (conf: {pattern_confidence:.2f})")
                        # Use pattern-based classification
                        classification.detected_type = pattern_type
                        classification.confidence = max(classification.confidence, pattern_confidence)
                
                print(f"    -> Type: {classification.detected_type.value} (confidence: {classification.confidence:.2f})")
                
                # Detect entities to help separate documents of same type (skip for very short text)
                entities = []
                if classification.detected_type != DocumentType.UNKNOWN and text_len >= 50:
                    print(f"  Page {page_num}: Detecting entities (persons/organizations)...")
                    entities = self.detect_entities_in_document(page_text_english[:6000], classification.detected_type)
                    if entities:
                        entity_names = [e.name for e in entities[:3]]  # Show first 3
                        print(f"    -> Entities: {', '.join(entity_names)}")
                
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
                
                # Check if current group has reached MAX PAGES for its document type (prevents 38 pages -> 1 deed)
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
                    print(f"    -> Completed {current_group['detected_type'].value} (page limit {max_for_current} reached, pages {current_group['start_page']}-{current_group['end_page']})")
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
                            print(f"    -> Continues {classification.detected_type.value} for {primary_entity} (pages {current_group['start_page']}-{page_num})")
                        else:
                            # Different entity, start new document
                            detected_documents.append(current_group)
                            print(f"    -> Completed {current_group['detected_type'].value} for {current_entity} (pages {current_group['start_page']}-{current_group['end_page']})")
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
                            print(f"    -> Continues {classification.detected_type.value} (pages {current_group['start_page']}-{page_num})")
                        else:
                            # At limit, start new document
                            detected_documents.append(current_group)
                            print(f"    -> Completed {current_group['detected_type'].value} (page limit, pages {current_group['start_page']}-{current_group['end_page']})")
                            current_group = None
                
                # CRITICAL FIX: If current group doesn't match this page, save it before starting new one
                elif current_group is not None:
                    # Save the previous group before starting a new one
                    detected_documents.append(current_group)
                    entity_info = f" for {current_group.get('primary_entity', 'unknown')}" if current_group.get('primary_entity') else ""
                    print(f"    -> Completed {current_group['detected_type'].value}{entity_info} (pages {current_group['start_page']}-{current_group['end_page']})")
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
                    print(f"    -> New {classification.detected_type.value}{entity_info} detected (page {page_num})")
            
            except Exception as e:
                print(f"  Page {page_num}: Error processing page: {e}")
                continue
        
        # Don't forget the last group
        if current_group is not None:
            detected_documents.append(current_group)
            entity_info = f" for {current_group.get('primary_entity', 'unknown')}" if current_group.get('primary_entity') else ""
            print(f"    -> Completed {current_group['detected_type'].value}{entity_info} (pages {current_group['start_page']}-{current_group['end_page']})")
        
        print(f"\n[OK] Detected {len(detected_documents)} document(s) in PDF")
        return detected_documents

    def _get_thread_parser(self) -> LlamaParse:
        """
        Get or create a LlamaParse instance for the current thread.
        This avoids asyncio event loop conflicts when parsing in parallel.
        """
        if not hasattr(self._thread_local, 'parser'):
            self._thread_local.parser = LlamaParse(**self._parser_config)
        return self._thread_local.parser
    
    @property
    def parser(self) -> LlamaParse:
        """Get parser - returns thread-local parser if in parallel context, else default."""
        if hasattr(self._thread_local, 'parser'):
            return self._thread_local.parser
        return self._default_parser
    
    @parser.setter
    def parser(self, value: LlamaParse):
        """Set parser - stores in thread-local storage if in parallel context."""
        if hasattr(self._thread_local, 'parser'):
            self._thread_local.parser = value
        else:
            self._default_parser = value
    
    def _process_single_file(
        self,
        file_path: str,
        file_idx: int,
        total_files: int,
        document_slots: Dict[str, str]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str], List[Any]]:
        """
        Process a single file (PDF or image) and return results.
        This method is designed to be called in parallel.
        
        Returns:
            Tuple of (document_classifications_list, document_extractions_list, file_paths_list, seal_analyses_list)
            Each list contains dicts with 'key' and 'value' entries for thread-safe merging.
        """
        # Ensure thread-local parser exists for this thread
        self._get_thread_parser()
        
        file_name = os.path.basename(file_path)
        file_type = get_file_type(file_path)
        
        document_classifications_list = []
        document_extractions_list = []
        file_paths_list = []
        seal_analyses_list = []
        
        print(f"\n{'='*70}")
        print(f"Processing File {file_idx+1}/{total_files}: {file_name} ({file_type.upper()})")
        print(f"{'='*70}")
        
        if file_type == 'unsupported':
            print(f"[!] Unsupported file type: {file_path}")
            print(f"  Supported extensions: {SUPPORTED_EXTENSIONS}")
            return document_classifications_list, document_extractions_list, file_paths_list, seal_analyses_list
        
        try:
            # Thread-safe counter increment
            with self._doc_counter_lock:
                self._doc_counter += 1
                doc_counter = self._doc_counter
            
            if file_type == 'pdf':
                # NEW STRATEGY: Parse entire PDF first, then detect boundaries
                # Step 1: Parse complete document with maximum quality
                parsed_data = self.parse_document_complete(file_path)
                
                # Step 2: Detect document boundaries within parsed text
                boundaries = self.detect_document_boundaries(parsed_data)
                
                if not boundaries.boundaries:
                    print(f"[!] No document boundaries detected in {file_name}")
                    doc_key = f"doc_{doc_counter}_{file_name}"
                    document_classifications_list.append({
                        'key': doc_key,
                        'value': DocumentClassification(
                            detected_type=DocumentType.UNKNOWN,
                            confidence=0.0,
                            is_readable=False,
                            quality_issues=["No document boundaries detected"]
                        )
                    })
                    document_extractions_list.append({
                        'key': doc_key,
                        'value': {"error": "No boundaries detected"}
                    })
                    file_paths_list.append({'key': doc_key, 'value': file_path})
                    return document_classifications_list, document_extractions_list, file_paths_list, seal_analyses_list
                
                # Step 3: Extract text for each detected document segment
                print(f"\n{'='*70}")
                print(f"PHASE 3: EXTRACTING DOCUMENTS FROM BOUNDARIES")
                print(f"{'='*70}")
                
                for doc_idx, boundary in enumerate(boundaries.boundaries):
                    with self._doc_counter_lock:
                        self._doc_counter += 1
                        doc_counter = self._doc_counter
                    
                    doc_type = boundary.detected_type
                    pages_info = f"pages_{boundary.start_page}-{boundary.end_page}"
                    
                    # Extract text for this segment from parsed pages
                    segment_pages = parsed_data["pages"][boundary.start_page - 1:boundary.end_page]
                    segment_text = "\n\n".join([page["text"] for page in segment_pages])
                    
                    # Create unique key for this document
                    doc_key = f"doc_{doc_counter}_{doc_type.value}_{pages_info}"
                    
                    print(f"\n  Processing segment {doc_idx+1}/{len(boundaries.boundaries)}: {doc_type.value} ({pages_info})")
                    print(f"    -> Confidence: {boundary.confidence:.2f}")
                    if boundary.key_indicators:
                        print(f"    -> Indicators: {', '.join(boundary.key_indicators[:3])}")
                    
                    # Classify this segment (verify/reclassify if needed)
                    if doc_type == DocumentType.UNKNOWN or boundary.confidence < 0.5:
                        print(f"    -> Re-classifying (low confidence)...")
                        classification = self.classify_document(segment_text[:10000])
                        
                        # Pattern-based fallback: always run to catch PAN/Aadhaar that LLM may miss
                        pattern_type, pattern_confidence = reclassify_by_patterns(segment_text, classification.detected_type)
                        if pattern_confidence > 0.5:
                            # Prefer pattern result for identity docs (PAN, Aadhaar) - LLM often mislabels when deed text is mixed in
                            if pattern_type in (DocumentType.PAN_CARD, DocumentType.AADHAAR_CARD) and pattern_confidence >= 0.7:
                                classification.detected_type = pattern_type
                                classification.confidence = max(classification.confidence, pattern_confidence)
                                print(f"    -> Pattern override: {pattern_type.value} (conf: {pattern_confidence:.2f}) - identity doc")
                            elif classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                                classification.detected_type = pattern_type
                                classification.confidence = max(classification.confidence, pattern_confidence)
                        
                        doc_type = classification.detected_type
                        print(f"    -> Re-classified as: {doc_type.value} (conf: {classification.confidence:.2f})")
                    else:
                        # Use boundary detection result (trust pattern-based PAN/Aadhaar)
                        classification = DocumentClassification(
                            detected_type=doc_type,
                            confidence=boundary.confidence,
                            is_readable=True,
                            quality_issues=None
                        )
                    
                    # Store classification
                    document_classifications_list.append({'key': doc_key, 'value': classification})
                    file_paths_list.append({'key': doc_key, 'value': f"{file_path} ({pages_info})"})
                    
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
                    document_extractions_list.append({'key': doc_key, 'value': extraction})
                    if seal_analysis:
                        seal_analyses_list.append(seal_analysis)
                
                print(f"{'='*70}\n")
            
            else:  # Image file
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
                
                if not doc_text or len(doc_text.strip()) < 20:
                    expected_type_str = document_slots.get(file_path)
                    slot_type = None
                    if expected_type_str:
                        try:
                            slot_type = DocumentType(expected_type_str)
                            print(f"[!] Could not extract text from image {file_name}; counting as {slot_type.value} (from upload slot)")
                        except (ValueError, KeyError):
                            pass
                    if slot_type is None:
                        print(f"[!] Could not extract text from image {file_name}")
                        slot_type = DocumentType.UNKNOWN
                        doc_key = f"doc_{doc_counter}_{file_name}"
                        document_classifications_list.append({
                            'key': doc_key,
                            'value': DocumentClassification(
                                detected_type=slot_type,
                                confidence=0.0,
                                is_readable=False,
                                quality_issues=["Could not extract text from image"]
                            )
                        })
                    else:
                        doc_key = f"doc_{doc_counter}_{slot_type.value}_{file_name}"
                        document_classifications_list.append({
                            'key': doc_key,
                            'value': DocumentClassification(
                                detected_type=slot_type,
                                confidence=0.4,
                                is_readable=False,
                                quality_issues=["Uploaded but could not extract text - counted by slot"]
                            )
                        })
                    document_extractions_list.append({'key': doc_key, 'value': {"error": "Text extraction failed", "source_pages": [1]}})
                    file_paths_list.append({'key': doc_key, 'value': file_path})
                    return document_classifications_list, document_extractions_list, file_paths_list, seal_analyses_list
                
                # Detect language and translate if needed
                print(f"  Detecting language...")
                lang_detection = self.detect_language(doc_text)
                
                if lang_detection.needs_translation:
                    print(f"  Translating from {lang_detection.language_name}...")
                    doc_text = self.translate_to_english(doc_text, lang_detection.language_name)
                
                # Classify document
                print(f"  Classifying document...")
                classification = self.classify_document(doc_text)
                
                # If classification is UNKNOWN or low confidence, try pattern-based reclassification then slot hint
                if classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.4:
                    pattern_type, pattern_confidence = reclassify_by_patterns(doc_text, classification.detected_type)
                    if pattern_confidence > 0.5:
                        print(f"    -> LLM classified as: {classification.detected_type.value} (conf: {classification.confidence:.2f})")
                        print(f"    -> Pattern-based reclassification: {pattern_type.value} (conf: {pattern_confidence:.2f})")
                        classification.detected_type = pattern_type
                        classification.confidence = max(classification.confidence, pattern_confidence)
                    # If still UNKNOWN/low and we have an expected type from UI slot, use it so uploaded doc counts as present
                    expected_type_str = document_slots.get(file_path)
                    if (classification.detected_type == DocumentType.UNKNOWN or classification.confidence < 0.5) and expected_type_str:
                        try:
                            slot_type = DocumentType(expected_type_str)
                            print(f"    -> Using upload slot type: {slot_type.value}")
                            classification.detected_type = slot_type
                            classification.confidence = max(classification.confidence, 0.5)
                        except (ValueError, KeyError):
                            pass
                
                doc_type = classification.detected_type
                print(f"    -> Type: {doc_type.value} (confidence: {classification.confidence:.2f})")
                
                doc_key = f"doc_{doc_counter}_{doc_type.value}_{file_name}"
                document_classifications_list.append({'key': doc_key, 'value': classification})
                file_paths_list.append({'key': doc_key, 'value': file_path})
                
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
                document_extractions_list.append({'key': doc_key, 'value': extraction})
                if seal_analysis:
                    seal_analyses_list.append(seal_analysis)
        
        except Exception as e:
            print(f"[X] Error processing {file_name}: {e}")
            with self._doc_counter_lock:
                self._doc_counter += 1
                doc_counter = self._doc_counter
            doc_key = f"doc_{doc_counter}_{file_name}_error"
            document_classifications_list.append({
                'key': doc_key,
                'value': DocumentClassification(
                    detected_type=DocumentType.UNKNOWN,
                    confidence=0.0,
                    is_readable=False,
                    quality_issues=[f"Processing error: {str(e)}"]
                )
            })
            document_extractions_list.append({'key': doc_key, 'value': {"error": str(e)}})
            file_paths_list.append({'key': doc_key, 'value': file_path})
        
        return document_classifications_list, document_extractions_list, file_paths_list, seal_analyses_list

    def verify_documents_only(
        self,
        documents: List[str],  # List of file paths (PDFs or images)
        document_slots: Optional[Dict[str, str]] = None  # Optional: path -> expected type (e.g. "aadhaar_card")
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
            document_slots: Optional dict mapping file_path -> expected document type (e.g. "aadhaar_card").
                When provided, uploaded documents are counted as present for that type even if parsing
                fails or classification is uncertain (so UI slot labels are respected).
            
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
        document_slots = document_slots or {}
        
        document_extractions = {}
        document_classifications = {}
        file_paths = {}  # Track original file paths
        seal_analyses = []  # Seal and signature analysis results
        
        # Reset thread-safe counter
        with self._doc_counter_lock:
            self._doc_counter = 0
        
        total_files = len(documents)
        
        print(f"\n{'='*70}")
        print("EKAKSH V3 - COMPREHENSIVE DOCUMENT VERIFICATION")
        print(f"{'='*70}")
        print(f"Processing {total_files} file(s)...")
        print(f"Supported formats: PDF, {', '.join(ext.upper() for ext in SUPPORTED_IMAGE_EXTENSIONS)}")
        print()
        
        # Process files in parallel using ThreadPoolExecutor
        # Use min of (total_files, 5) workers to avoid overwhelming the API
        max_workers = min(total_files, 5)
        print(f"Processing {total_files} file(s) in parallel (max {max_workers} workers)...")
        print()
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all file processing tasks
            future_to_file = {
                executor.submit(
                    self._process_single_file,
                    file_path,
                    file_idx,
                    total_files,
                    document_slots
                ): (file_idx, file_path)
                for file_idx, file_path in enumerate(documents)
            }
            
            # Collect results as they complete
            for future in as_completed(future_to_file):
                file_idx, file_path = future_to_file[future]
                try:
                    classifications_list, extractions_list, paths_list, seals_list = future.result()
                    
                    # Merge results into main dictionaries
                    for item in classifications_list:
                        document_classifications[item['key']] = item['value']
                    for item in extractions_list:
                        document_extractions[item['key']] = item['value']
                    for item in paths_list:
                        file_paths[item['key']] = item['value']
                    seal_analyses.extend(seals_list)
                    
                except Exception as e:
                    file_name = os.path.basename(file_path)
                    print(f"[X] Error processing {file_name}: {e}")
                    with self._doc_counter_lock:
                        self._doc_counter += 1
                        doc_counter = self._doc_counter
                    doc_key = f"doc_{doc_counter}_{file_name}_error"
                    document_classifications[doc_key] = DocumentClassification(
                        detected_type=DocumentType.UNKNOWN,
                        confidence=0.0,
                        is_readable=False,
                        quality_issues=[f"Processing error: {str(e)}"]
                    )
                    document_extractions[doc_key] = {"error": str(e)}
                    file_paths[doc_key] = file_path
        
        # Get final doc counter for reporting
        with self._doc_counter_lock:
            doc_counter = self._doc_counter
        
        # ================================================================
        # PHASE 2: LLM-BASED VERIFICATION
        # ================================================================
        
        print(f"\n{'='*70}")
        print("PHASE 2: LLM-BASED VERIFICATION")
        print(f"{'='*70}")
        
        # Analyze document presence (still needed to know what's missing)
        print("\n[1/2] Analyzing document presence...")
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
        
        # Get list of documents present
        documents_present = list(set(
            c.detected_type.value for c in document_classifications.values() 
            if c.detected_type.value != "unknown"
        ))
        
        print(f"  -> Documents present: {documents_present}")
        print(f"  -> Missing critical: {missing_critical}")
        print(f"  -> Missing important: {missing_important}")
        
        # LLM-based verification with embedded rules
        # The LLM will perform all consistency checks, comparisons, and generate recommendations
        print("\n[2/2] Running LLM-based verification with rules... (this may take 1–2 minutes)")
        print("       The LLM will check:")
        print("       • Required documents present")
        print("       • Buyer identity verification (Aadhaar/PAN vs Sale Deed)")
        print("       • Property details consistency (Survey numbers, descriptions)")
        print("       • Ownership chain (Seller vs 7/12 owner)")
        print("       • ID document validity")
        import sys
        sys.stdout.flush()
        
        try:
            result = self.verify_documents_with_rules(
                document_extractions=document_extractions,
                document_classifications=document_classifications,
                documents_present=documents_present,
                missing_critical=missing_critical,
                missing_important=missing_important,
            )
            
            # Add legacy fields for backward compatibility
            result.documents_missing_recommended = missing_recommended
            result.document_presence_details = [d.model_dump() if hasattr(d, 'model_dump') else d for d in presence_details]
            result.seal_signature_analysis = [s.model_dump() if hasattr(s, 'model_dump') else s for s in seal_analyses]
            
        except Exception as e:
            print(f"  [X] Verification failed: {e}")
            sys.stdout.flush()
            raise
        
        print("  [OK] Verification result generated.")
        print(f"  -> Decision: {result.decision.value}")
        print(f"  -> Rules checked: {len(result.rule_checks)}")
        for check in result.rule_checks:
            status_icon = "✓" if check.status == "PASS" else "✗" if check.status == "FAIL" else "?"
            print(f"     {status_icon} {check.rule_name}: {check.status}")
        sys.stdout.flush()
        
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
            # Fast path: only full extraction for 4 document types (sale deed, aadhaar, pan, 7/12); rest later
            if doc_type == DocumentType.SALE_DEED:
                extraction = self.extract_sale_deed(doc_text)
            elif doc_type == DocumentType.PROPERTY_CARD_7_12:
                extraction = self.extract_property_card_712(doc_text)
            elif doc_type == DocumentType.AADHAAR_CARD:
                extraction = self.extract_aadhaar(doc_text)
            elif doc_type == DocumentType.PAN_CARD:
                extraction = self.extract_pan(doc_text)
            else:
                # Other doc types: minimal extraction for now (re-enable full extraction later)
                extraction = self.extract_generic_document(doc_text)
            # Commented out for speed; re-enable when supporting more doc types:
            # elif doc_type == DocumentType.GIFT_DEED:
            #     extraction = self.extract_sale_deed(doc_text)
            # elif doc_type == DocumentType.ENCUMBRANCE_CERTIFICATE:
            #     extraction = self.extract_encumbrance_certificate(doc_text)
            # elif doc_type == DocumentType.VOTER_ID:
            #     extraction = self.extract_voter_id(doc_text)
            # elif doc_type == DocumentType.DRIVING_LICENSE:
            #     extraction = self.extract_driving_license(doc_text)
            # elif doc_type == DocumentType.PASSPORT:
            #     extraction = self.extract_passport(doc_text)
            # elif doc_type == DocumentType.POWER_OF_ATTORNEY:
            #     extraction = self.extract_power_of_attorney(doc_text)
            # elif doc_type == DocumentType.PROPERTY_TAX_RECEIPT:
            #     extraction = self.extract_property_tax_receipt(doc_text)
            # elif doc_type in [DocumentType.NOC_SOCIETY, DocumentType.NOC_BANK, DocumentType.NOC_MUNICIPAL]:
            #     extraction = self.extract_noc(doc_text)
            # elif doc_type == DocumentType.MUTATION_ENTRY:
            #     extraction = self.extract_mutation_entry(doc_text)
            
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
            
            print(f"    [OK] Extraction complete")
            
            # Seal and signature analysis disabled for fast UI; re-enable later
            # relevant_for_seal = [
            #     DocumentType.SALE_DEED, DocumentType.GIFT_DEED, DocumentType.PROPERTY_CARD_7_12,
            #     DocumentType.ENCUMBRANCE_CERTIFICATE, DocumentType.NOC_SOCIETY, DocumentType.NOC_BANK,
            #     DocumentType.MUTATION_ENTRY, DocumentType.POWER_OF_ATTORNEY
            # ]
            # if doc_type in relevant_for_seal:
            #     print(f"    Analyzing seals and signatures...")
            #     try:
            #         seal_analysis = self.analyze_seals_signatures(doc_text, doc_type)
            #         print(f"    [OK] Seal analysis complete")
            #     except Exception as se:
            #         print(f"    [!] Seal analysis error: {se}")
            
            return extraction_dict, None  # seal_analysis disabled for speed
            
        except Exception as e:
            print(f"    [X] Extraction error: {e}")
            return {
                "error": str(e),
                "raw_text": doc_text[:1000],
                "source_pages": doc_data.get("pages", [])
            }, None

