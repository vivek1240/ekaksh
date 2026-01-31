"""
Ekaksh - Structured data extraction and seal/signature analysis.
"""
from typing import List, Optional

from llama_index.program.openai import OpenAIPydanticProgram

from constants import DocumentType
from models import (
    SaleDeedExtraction,
    PropertyCard712Extraction,
    AadhaarExtraction,
    PANExtraction,
    EncumbranceCertificateExtraction,
    VoterIDExtraction,
    DrivingLicenseExtraction,
    PassportExtraction,
    PowerOfAttorneyExtraction,
    PropertyTaxReceiptExtraction,
    NOCExtraction,
    MutationEntryExtraction,
    GenericDocumentExtraction,
    SealSignatureAnalysis,
)


class ExtractionMixin:
    """Mixin for document extraction and seal analysis. Requires self.llm."""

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
