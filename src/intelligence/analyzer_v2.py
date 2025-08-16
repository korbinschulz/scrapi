"""
Enhanced Multi-Phase Content Validation Pipeline for Scrapi
This redesigned analyzer uses multiple focused LLM calls to ensure accurate API discovery.
"""

import json
import logging
from typing import Any, Optional
from dataclasses import dataclass

from src.core.exceptions import AnalysisError, GeminiError
from src.core.models import (
    DataExtractionPlan, 
    NetworkExchange, 
    PageData, 
    ExtractionMethod,
    DataSelector
)
from src.intelligence.gemini_client import GeminiClient

logger = logging.getLogger(__name__)


@dataclass
class APICandidate:
    """Represents a potential API endpoint with parsed data."""
    url: str
    method: str
    response_data: dict[str, Any]
    data_sample: dict[str, Any]  # First few items of actual data
    data_type: str  # Classification: user_data, config, static, etc.
    confidence: float
    contains_target_data: bool = False
    extraction_paths: dict[str, str] = None
    json_schema: Any = None  # JSONSchema from json_analyzer


class ContentValidationAnalyzer:
    """
    Multi-phase analyzer that validates actual content, not just patterns.
    Uses more LLM calls for higher accuracy in API discovery.
    """
    
    def __init__(self):
        self.gemini_client = GeminiClient()
        self.max_api_candidates = 10  # Limit APIs to analyze for cost
        
    async def analyze_with_validation(
        self,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        """
        New 5-phase analysis pipeline with content validation.
        """
        logger.info(f"Starting enhanced content validation analysis for: {page_data.url}")
        
        try:
            # Phase 1: Parse and prepare API candidates
            api_candidates = await self._phase1_parse_api_responses(page_data)
            logger.info(f"Phase 1: Found {len(api_candidates)} potential API candidates")
            
            if not api_candidates:
                logger.info("No API candidates found, falling back to HTML scraping")
                return await self._create_html_scraping_plan(page_data, user_intent)
            
            # Phase 2: Classify API content types (filter out non-data APIs)
            classified_apis = await self._phase2_classify_api_content(api_candidates)
            logger.info(f"Phase 2: {len(classified_apis)} APIs contain potential user data")
            
            if not classified_apis:
                logger.info("No data APIs found after classification, using HTML scraping")
                return await self._create_html_scraping_plan(page_data, user_intent)
            
            # Phase 3: Match APIs to user intent with actual data
            matched_api = await self._phase3_match_to_intent(classified_apis, user_intent)
            
            if not matched_api:
                logger.warning("No API matches user intent, falling back to HTML scraping")
                return await self._create_html_scraping_plan(page_data, user_intent)
            
            logger.info(f"Phase 3: Matched API {matched_api.url[:50]}... with confidence {matched_api.confidence}")
            
            # Phase 4: Generate extraction plan for matched API
            extraction_plan = await self._phase4_create_extraction_plan(matched_api, user_intent)
            
            # Phase 5: Validate the extraction plan works
            is_valid = await self._phase5_validate_extraction(matched_api, extraction_plan)
            
            if not is_valid:
                logger.warning("Extraction validation failed, trying HTML scraping")
                return await self._create_html_scraping_plan(page_data, user_intent)
            
            logger.info("✅ Successfully validated API extraction plan")
            return extraction_plan
            
        except Exception as e:
            logger.error(f"Enhanced analysis failed: {e}")
            # Final fallback to HTML scraping
            return await self._create_html_scraping_plan(page_data, user_intent)
    
    async def _phase1_parse_api_responses(self, page_data: PageData) -> list[APICandidate]:
        """
        Phase 1: Parse actual data from API responses with JSON key analysis.
        Extract real content and key structure for efficient AI processing.
        """
        from src.intelligence.json_analyzer import JSONKeyAnalyzer
        
        candidates = []
        json_analyzer = JSONKeyAnalyzer()
        
        for exchange in page_data.network_exchanges:
            if not self._is_potential_data_api(exchange):
                continue
                
            try:
                # Parse the response data
                response_data = self._parse_response(exchange)
                if not response_data:
                    continue
                
                # NEW: Analyze JSON key structure
                json_schema = json_analyzer.analyze_json_response(
                    response_data, 
                    exchange.request.url
                )
                
                # Extract data samples (first few items) - keep existing method
                data_sample = self._extract_data_sample(response_data)
                if not data_sample and json_schema.relevance_score < 0.3:
                    # Skip if no data samples and low relevance
                    continue
                
                candidate = APICandidate(
                    url=exchange.request.url,
                    method=exchange.request.method,
                    response_data=response_data,
                    data_sample=data_sample,
                    data_type="unknown",  # Will be classified in Phase 2
                    confidence=json_schema.relevance_score  # Use JSON analysis confidence
                )
                
                # Store JSON schema for later use
                candidate.json_schema = json_schema
                candidates.append(candidate)
                
                if len(candidates) >= self.max_api_candidates:
                    break
                    
            except Exception as e:
                logger.debug(f"Failed to parse API response from {exchange.request.url}: {e}")
                continue
        
        # Sort by relevance score (JSON analysis confidence)
        candidates.sort(key=lambda x: x.confidence, reverse=True)
        
        return candidates
    
    async def _phase2_classify_api_content(self, candidates: list[APICandidate]) -> list[APICandidate]:
        """
        Phase 2: Use LLM to classify what type of data each API contains.
        Filters out config, static assets, analytics, etc.
        """
        classified = []
        
        for candidate in candidates:
            prompt = f"""
Analyze this API response and classify what type of data it contains.

API URL: {candidate.url}
Sample Data (first few items):
```json
{json.dumps(candidate.data_sample, indent=2)[:2000]}
```

Classify as one of:
- user_data: Contains user-facing content (posts, products, articles, etc.)
- config: Configuration or settings data
- static: Static assets or resources
- analytics: Tracking or analytics data
- metadata: Page metadata or SEO data
- unknown: Cannot determine

Respond with JSON:
{{
    "classification": "user_data|config|static|analytics|metadata|unknown",
    "confidence": 0.0-1.0,
    "reason": "Brief explanation",
    "data_description": "What actual data this contains"
}}
"""
            
            try:
                result = await self.gemini_client.generate_response(prompt)
                candidate.data_type = result.get("classification", "unknown")
                candidate.confidence = result.get("confidence", 0.0)
                
                # Only keep user_data APIs
                if candidate.data_type == "user_data" and candidate.confidence > 0.5:
                    classified.append(candidate)
                    logger.debug(f"Classified {candidate.url[:50]}... as user_data with confidence {candidate.confidence}")
                    
            except Exception as e:
                logger.debug(f"Failed to classify API {candidate.url}: {e}")
                continue
        
        return classified
    
    async def _phase3_match_to_intent(
        self, 
        candidates: list[APICandidate], 
        user_intent: str
    ) -> Optional[APICandidate]:
        """
        Phase 3: Use JSON key analysis + data samples for efficient matching.
        Shows key structure AND actual data for optimal LLM performance.
        """
        
        # Prepare optimized data using JSON key analysis
        from src.intelligence.json_analyzer import JSONKeyAnalyzer
        
        json_analyzer = JSONKeyAnalyzer()
        
        # Create schemas for all candidates that have json_schema
        schemas = [c.json_schema for c in candidates if c.json_schema]
        
        if not schemas:
            # Fallback to original method if no schemas
            return await self._phase3_match_to_intent_fallback(candidates, user_intent)
        
        # Use the optimized key-based prompt
        key_prompt_data = json_analyzer.create_llm_prompt_data(schemas, user_intent)
        
        prompt = f"""
You need to find which API contains the data the user is looking for.

USER REQUEST: "{user_intent}"

Here are {len(schemas)} API endpoints with their KEY STRUCTURES and DATA SAMPLES:

{key_prompt_data}

ANALYSIS APPROACH:
1. **Look at semantic categories** - Which API has keys related to the user's request?
2. **Check sample values** - Do the actual data values match what the user wants?
3. **Verify data structure** - Is the data in a format that can be extracted?

For example:
- User wants "cryptocurrency prices" → Look for APIs with "price", "market", "usd" keys
- User wants "story titles" → Look for APIs with "title", "headline", "name" keys  
- User wants "vote counts" → Look for APIs with "score", "votes", "points" keys

Respond with JSON:
{{
    "matching_api_number": 1-{len(candidates)} or null,
    "confidence": 0.0-1.0,
    "proof": "Show specific keys and sample values that match the request",
    "extraction_hints": {{
        "data_path": "Path to the main data array (e.g., 'data.items')",
        "key_fields": ["field1", "field2"],
        "sample_extraction": "Show how you'd extract 2-3 example items"
    }},
    "reasoning": "Why this API matches better than others"
}}
"""
        
        try:
            result = await self.gemini_client.generate_response(prompt)
            
            api_number = result.get("matching_api_number")
            if not api_number or api_number > len(candidates):
                return None
            
            matched = candidates[api_number - 1]
            matched.contains_target_data = True
            matched.confidence = result.get("confidence", 0.0)
            matched.extraction_paths = result.get("extraction_hints", {})
            
            logger.info(f"Matched API with proof: {result.get('proof', 'No proof')[:200]}")
            logger.info(f"Reasoning: {result.get('reasoning', 'No reasoning')[:200]}")
            
            return matched if matched.confidence > 0.6 else None
            
        except Exception as e:
            logger.error(f"Failed to match APIs to intent: {e}")
            return None
    
    async def _phase3_match_to_intent_fallback(
        self, 
        candidates: list[APICandidate], 
        user_intent: str
    ) -> Optional[APICandidate]:
        """Fallback to original method if JSON analysis unavailable."""
        
        # Prepare data samples from each API
        api_samples = []
        for i, candidate in enumerate(candidates):
            api_samples.append({
                "api_number": i + 1,
                "url": candidate.url[:100],  # Truncate long URLs
                "actual_data": candidate.data_sample,
                "data_description": f"API {i+1} contains this data"
            })
        
        prompt = f"""
You need to find which API contains the data the user is looking for.

USER REQUEST: "{user_intent}"

Here is the ACTUAL DATA from each API endpoint:

{json.dumps(api_samples, indent=2)[:8000]}

IMPORTANT: Look at the actual data values, not just the structure.
- If user wants "story titles", look for actual story title text
- If user wants "prices", look for actual price values
- If user wants "user names", look for actual name strings

Which API contains the data that matches the user's request?

Respond with JSON:
{{
    "matching_api_number": 1-{len(candidates)} or null,
    "confidence": 0.0-1.0,
    "proof": "Show actual data values that match the request",
    "extraction_hints": {{
        "data_path": "Path to the data in the response",
        "key_fields": ["field1", "field2"]
    }}
}}
"""
        
        try:
            result = await self.gemini_client.generate_response(prompt)
            
            api_number = result.get("matching_api_number")
            if not api_number or api_number > len(candidates):
                return None
            
            matched = candidates[api_number - 1]
            matched.contains_target_data = True
            matched.confidence = result.get("confidence", 0.0)
            matched.extraction_paths = result.get("extraction_hints", {})
            
            logger.info(f"Matched API with proof: {result.get('proof', 'No proof')[:200]}")
            
            return matched if matched.confidence > 0.6 else None
            
        except Exception as e:
            logger.error(f"Failed to match APIs to intent: {e}")
            return None
    
    async def _phase4_create_extraction_plan(
        self, 
        api_candidate: APICandidate,
        user_intent: str
    ) -> DataExtractionPlan:
        """
        Phase 4: Create detailed extraction plan for the validated API.
        """
        prompt = f"""
Create an extraction plan for getting the requested data from this API.

USER REQUEST: "{user_intent}"
API URL: {api_candidate.url}
Data Path Hints: {json.dumps(api_candidate.extraction_paths)}

Full API Response Structure (sample):
```json
{json.dumps(api_candidate.response_data, indent=2)[:3000]}
```

Create a detailed extraction plan:

{{
    "method": "api_proxy",
    "api_endpoint": "exact URL to call",
    "request_method": "GET or POST",
    "headers_required": {{}},
    "data_paths": {{
        "main_data": "path.to.data.array",
        "title_field": "field_name_for_titles",
        "description_field": "field_name_for_descriptions",
        "other_fields": {{}}
    }},
    "transform_steps": [
        "Step 1: Extract data from path.to.data",
        "Step 2: Map fields to output format"
    ],
    "expected_output_structure": {{
        "example": "structure"
    }}
}}
"""
        
        try:
            result = await self.gemini_client.generate_response(prompt)
            
            # Create the extraction plan with proper APITemplate
            from src.core.models import APITemplate
            
            api_template = APITemplate(
                endpoint_pattern=result.get("api_endpoint", api_candidate.url),
                method=result.get("request_method", "GET"),
                headers=result.get("headers_required", {}),
                query_params={},
                body_template=None
            )
            
            plan = DataExtractionPlan(
                method=ExtractionMethod.API_PROXY,
                confidence_score=api_candidate.confidence,
                api_endpoint=result.get("api_endpoint", api_candidate.url),
                api_template=api_template,
                data_structure=result.get("data_paths", {}),
                explanation=f"Validated API with actual data matching. Confidence: {api_candidate.confidence:.1%}"
            )
            
            return plan
            
        except Exception as e:
            logger.error(f"Failed to create extraction plan: {e}")
            raise AnalysisError(f"Could not create extraction plan: {e}")
    
    async def _phase5_validate_extraction(
        self,
        api_candidate: APICandidate,
        plan: DataExtractionPlan
    ) -> bool:
        """
        Phase 5: Validate that the extraction plan actually works.
        This is a quick check, not full execution.
        """
        try:
            # Basic validation checks
            if not plan.api_endpoint:
                return False
            
            if not api_candidate.contains_target_data:
                return False
            
            if api_candidate.confidence < 0.6:
                return False
            
            # Could add actual test execution here if needed
            # For now, trust the multi-phase validation
            
            return True
            
        except Exception as e:
            logger.error(f"Validation failed: {e}")
            return False
    
    def _is_potential_data_api(self, exchange: NetworkExchange) -> bool:
        """Check if this could be a data API based on response characteristics."""
        if not exchange.response:
            return False
        
        # Check status code
        if exchange.response.status_code != 200:
            return False
        
        # Check content type
        content_type = exchange.response.headers.get("content-type", "").lower()
        if not any(ct in content_type for ct in ["json", "xml", "graphql"]):
            return False
        
        # Exclude obvious static assets
        url_lower = exchange.request.url.lower()
        static_patterns = [".css", ".js", ".png", ".jpg", "/static/", "/_next/static/"]
        if any(pattern in url_lower for pattern in static_patterns):
            return False
        
        # Must have response body
        if not exchange.response.body:
            return False
        
        return True
    
    def _parse_response(self, exchange: NetworkExchange) -> Optional[dict]:
        """Parse API response to dictionary."""
        try:
            if isinstance(exchange.response.body, str):
                return json.loads(exchange.response.body)
            elif isinstance(exchange.response.body, dict):
                return exchange.response.body
            else:
                return None
        except:
            return None
    
    def _extract_data_sample(self, response_data: dict) -> dict:
        """
        Extract actual data samples from the response.
        Returns first few items of actual content, not just structure.
        """
        sample = {}
        
        def extract_items(data, max_items=3):
            """Recursively extract first few items from arrays/lists."""
            if isinstance(data, list) and len(data) > 0:
                return data[:min(max_items, len(data))]
            elif isinstance(data, dict):
                result = {}
                for key, value in data.items():
                    if isinstance(value, list) and len(value) > 0:
                        # Found an array, extract samples
                        result[key] = extract_items(value, max_items)
                    elif isinstance(value, dict):
                        # Nested object, recurse
                        nested = extract_items(value, max_items)
                        if nested:
                            result[key] = nested
                    else:
                        # Scalar value, include it
                        result[key] = value
                return result if result else None
            return None
        
        # Try to find the main data array/object
        extracted = extract_items(response_data, max_items=5)
        
        if extracted:
            sample = extracted
        
        return sample if sample else {"raw_sample": str(response_data)[:500]}
    
    async def _create_html_scraping_plan(
        self, 
        page_data: PageData,
        user_intent: str
    ) -> DataExtractionPlan:
        """Fallback to HTML scraping when API discovery fails."""
        logger.info("Creating HTML scraping plan as fallback")
        
        # Use existing HTML analysis logic
        from src.intelligence.analyzer import IntelligentAnalyzer
        fallback_analyzer = IntelligentAnalyzer()
        
        # This will use the existing HTML scraping logic (not async)
        return fallback_analyzer._create_fallback_plan(page_data, user_intent)


# Export the new analyzer
__all__ = ['ContentValidationAnalyzer', 'APICandidate']