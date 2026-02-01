"""
Ekaksh - Cross-document consistency checks and person profiles.
"""
from typing import Dict, Any, List, Tuple

from constants import DocumentType, ConsistencyCheckType, IssueSeverity
from models import ConsistencyCheckResult, PersonProfile
from utils import calculate_name_similarity, calculate_address_similarity, extract_numeric_part


class ConsistencyMixin:
    """Mixin for consistency checks. Requires self.llm (optional for some checks)."""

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
        
        # Compare identity document names (Aadhaar, PAN) with buyer/purchaser names only.
        # The provided Aadhaar and PAN belong to the buyer, not the seller.
        identity_names = {k: v for k, v in names_by_doc.items()
                        if 'aadhaar' in k.lower() or 'pan' in k.lower()}
        buyer_names = {k: v for k, v in names_by_doc.items()
                       if k not in identity_names and name_roles.get(k) == "buyer"}
        
        # Check each identity name against buyer/purchaser names only (not seller)
        for id_key, id_name in identity_names.items():
            for prop_key, prop_name in buyer_names.items():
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
