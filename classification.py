"""
Ekaksh - Language detection and document classification.
"""
from types import SimpleNamespace
from typing import List

from llama_index.program.openai import OpenAIPydanticProgram

from constants import DocumentType
from models import (
    LanguageDetection,
    DocumentClassification,
    DocumentEntity,
    DocumentEntitiesList,
)


class ClassificationMixin:
    """Mixin for language detection and document classification. Requires self.llm."""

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
