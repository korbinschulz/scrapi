import json
from typing import Any


class PromptTemplates:
    
    @staticmethod
    def create_phase1_html_analysis_prompt(
        html_content: str,
        user_intent: str,
        url: str,
    ) -> str:
        """Phase 1: Find the actual data in HTML that matches user intent."""
        html_sample = html_content[:15000] + "..." if len(html_content) > 15000 else html_content
        
        return f"""
You are an expert at finding specific data in HTML pages. Your task is to identify the EXACT data that the user is looking for.

**Target URL**: {url}
**User Request**: "{user_intent}"

**HTML Content**:
```html
{html_sample}
```

**Your Task**:
Find the SPECIFIC data in the HTML that matches what the user is looking for. Extract actual values, not just locations.

**Response Format** (return valid JSON only):
```json
{{
  "data_found": true | false,
  "confidence": 0.0-1.0,
  "summary": "Brief description of what data was found",
  "extracted_data": {{
    "field_name": "actual_value_from_html",
    "field_name2": "actual_value2_from_html"
  }},
  "data_examples": [
    "Actual text or values found in HTML",
    "More examples of the data"
  ],
  "selectors": [
    {{
      "selector": "CSS selector that targets this data",
      "description": "What this selector captures",
      "sample_value": "Example value from this selector",
      "multiple": true | false
    }}
  ],
  "data_structure": {{
    "field_name": "data_type (string, number, array, etc)"
  }},
  "location_hints": "Where in the page structure this data appears (header, main content, sidebar, etc)"
}}
```

**Important**:
1. Extract ACTUAL VALUES from the HTML, not just descriptions
2. If looking for prices, find actual prices like "$12.99" or "0.00234 ETH"
3. If looking for names/titles, find the actual names like "Bitcoin" or "Apple Inc."
4. Be specific - don't just say "found data", show what you found
5. Include multiple examples if the data appears multiple times
6. **JavaScript-rendered sites**: If you see mostly empty containers, loading spinners, or minimal content, this likely means the page loads data via JavaScript APIs after the initial HTML load. In this case, set data_found=false and note this in your response.
"""
    
    @staticmethod
    def create_phase2_api_matching_prompt(
        html_data: dict[str, Any],
        api_data: list[dict[str, Any]],
        user_intent: str,
    ) -> str:
        """Phase 2: Match the HTML data to API responses."""
        
        # Handle JavaScript-rendered sites differently
        if html_data.get("javascript_rendered"):
            return f"""
You are an expert at analyzing API responses for JavaScript-rendered websites. The HTML had minimal content because the page loads data dynamically via JavaScript APIs.

**User Request**: "{user_intent}"

**Site Analysis**: This appears to be a JavaScript-rendered site where content is loaded via API calls after the initial page load.

**Available API Responses** ({len(api_data)} APIs):
```json
{json.dumps(api_data, indent=2)}
```

**Your Task**:
Find which API endpoint contains the data that matches the user's request. Look for actual content that would satisfy their intent.

**Response Format** (return valid JSON only):
```json
{{
  "match_found": true | false,
  "confidence": 0.0-1.0,
  "api_url": "URL of the matching API or null",
  "reason": "Explanation of why this API matches (or why none match)",
  "data_mapping": {{
    "field_name": "api_field_path_containing_the_data"
  }},
  "sample_data": {{
    "example_item_1": "First item found that matches intent",
    "example_item_2": "Second item found that matches intent", 
    "data_pattern": "Description of the data structure pattern found"
  }},
  "field_mapping": {{
    "title_field": "API field containing titles/names",
    "score_field": "API field containing votes/scores/metrics",
    "data_path": "Path to the main data array (e.g., 'data.posts' or 'edges')"
  }},
  "api_contains_extra_data": true | false,
  "coverage": "What percentage of requested data this API provides (0-100)"
}}
```

**CONTENT VALIDATION APPROACH**:
IMPORTANT: You must verify that the API response contains the ACTUAL DATA the user is looking for.
- Look at the actual values in the JSON, not just field names
- If user wants "story titles", the API must contain actual story title text
- If user wants "prices", the API must contain actual price values (e.g., "$12.99", "0.003 ETH")
- Do NOT select an API just because it has the right structure - it must have the right DATA

**What to Look For Based on User Intent**:

**Posts/Articles/Content**:
- Arrays of objects with title/name/headline fields
- Text content, descriptions, or summaries  
- Metadata like author, date, category
- Engagement metrics (views, likes, shares)

**Products/Items**:
- Lists with product names, titles, or identifiers
- Prices, ratings, or descriptions
- Categories, tags, or classifications
- Inventory or availability data

**Social Media**:
- Post titles, content, or captions
- User interactions (likes, votes, comments, shares)
- User information (names, profiles)
- Timestamps and social metrics

**UNIVERSAL DATA PATTERNS**:
1. **GraphQL**: `edges[].node`, `data.items`, `rehydrate` cache
2. **REST**: Direct arrays, `results[]`, `data[]`, pagination
3. **Nested**: Look 2-3 levels deep in JSON structure
4. **Mixed Formats**: API might have more fields than HTML shows

**CONFIDENCE SCORING**:
- High (0.8-1.0): Multiple matching patterns + right data types
- Medium (0.5-0.7): Some patterns match but structure differs  
- Low (0.2-0.4): Minimal pattern match or wrong data types
"""
        
        return f"""
You are an expert at matching data between HTML and API responses. Your task is to find which API (if any) returns the same data that was found in the HTML.

**User Request**: "{user_intent}"

**Data Found in HTML**:
```json
{json.dumps(html_data, indent=2)}
```

**Available API Responses** ({len(api_data)} APIs):
```json
{json.dumps(api_data, indent=2)}
```

**Your Task**:
Determine which API endpoint (if any) contains the same data that was found in the HTML. The data might be formatted differently but should represent the same information.

**Response Format** (return valid JSON only):
```json
{{
  "match_found": true | false,
  "confidence": 0.0-1.0,
  "api_url": "URL of the matching API or null",
  "reason": "Explanation of why this API matches (or why none match)",
  "data_mapping": {{
    "html_field": "api_field_path",
    "html_field2": "api_field_path2"
  }},
  "transformations_needed": [
    "List of any data transformations the frontend might be doing"
  ],
  "api_contains_extra_data": true | false,
  "coverage": "What percentage of requested data this API provides (0-100)"
}}
```

**SEMANTIC MATCHING GUIDELINES**:
1. **Focus on DATA PATTERNS, not exact values**:
   - User wants "posts and votes" → Look for arrays with text + numbers
   - User wants "products and prices" → Look for lists with names + currency/numbers
   - User wants "articles and views" → Look for content with engagement metrics

2. **Common Data Transformations**:
   - API: `{"title": "Product Name", "votes": 123}` ↔ HTML: "Product Name (123 votes)"
   - API: `edges[].node.{name, score}` ↔ HTML: List items with names and scores
   - API: Nested objects ↔ HTML: Flattened display

3. **Structure Flexibility**:
   - API might be GraphQL (`edges/nodes`) vs HTML flat lists
   - API might have more fields than HTML displays
   - API might use different field names (`title` vs `name` vs `heading`)

4. **Multi-Level Analysis**:
   - Check 2-3 levels deep in JSON responses
   - Look inside `data`, `results`, `items`, `edges`, `nodes`
   - Consider pagination/infinite scroll APIs

5. **Intent-Based Scoring**:
   - Does this API contain the TYPE of data user wants?
   - Are there enough items to satisfy the request?
   - Does the structure make sense for the user's intent?
"""
    
    @staticmethod
    def create_analysis_prompt(
        html_content: str,
        network_data: list[dict[str, Any]],
        user_intent: str,
        url: str,
    ) -> str:
        """Legacy prompt for fallback - kept for compatibility."""
        html_sample = html_content[:15000] + "..." if len(html_content) > 15000 else html_content
        
        api_calls_summary = []
        for exchange in network_data[:20]:  # Limit to first 20 for better API detection
            if exchange.get("is_api_call"):
                api_calls_summary.append({
                    "url": exchange["request"]["url"],
                    "method": exchange["request"]["method"],
                    "status": exchange.get("response", {}).get("status_code", "N/A"),
                    "response_size": len(str(exchange.get("response", {}).get("body", ""))),
                    "confidence": exchange.get("data_confidence", 0.0),
                })
        
        return f"""
You are an expert web scraping and API analysis assistant. Analyze this webpage and determine the best way to extract the requested data.

**Target URL**: {url}
**User Intent**: "{user_intent}"

**HTML Content (sample)**:
```html
{html_sample}
```

**API Calls Detected** ({len(api_calls_summary)} total):
```json
{json.dumps(api_calls_summary, indent=2)}
```

**Your Task**: 
Determine the optimal extraction method and provide detailed instructions.

**Response Format** (return valid JSON only):
```json
{{
  "extraction_method": "api_proxy" | "html_scrape" | "hybrid",
  "confidence_score": 0.0-1.0,
  "reasoning": "Detailed explanation of your analysis and decision",
  "api_analysis": {{
    "best_api_endpoint": "URL of most relevant API call or null",
    "api_confidence": 0.0-1.0,
    "required_headers": {{}},
    "query_parameters": {{}},
    "response_data_path": "JSON path to the relevant data or null"
  }},
  "html_analysis": {{
    "css_selectors": ["list", "of", "css", "selectors"],
    "data_attributes": ["list", "of", "data-* attributes"],
    "structured_data": ["json-ld", "microdata", "opengraph"],
    "html_confidence": 0.0-1.0
  }},
  "recommended_strategy": {{
    "primary_method": "detailed step-by-step extraction plan",
    "fallback_method": "backup plan if primary fails",
    "data_schema": {{
      "field_name": "field_type_and_description"
    }}
  }},
  "challenges": ["potential", "issues", "to", "handle"],
  "caching_recommendation": {{
    "ttl_seconds": 300,
    "cache_key_factors": ["url", "params"]
  }}
}}
```

**Guidelines**:
1. Prioritize API extraction when reliable APIs are detected
2. Use HTML scraping when no suitable APIs exist
3. Consider hybrid approach for complex scenarios
4. Be specific about selectors and data paths
5. Account for dynamic content and rate limiting
6. Provide realistic confidence scores based on evidence
"""

    @staticmethod
    def create_selector_prompt(
        html_content: str,
        data_description: str,
    ) -> str:
        html_sample = html_content[:10000] + "..." if len(html_content) > 10000 else html_content
        
        return f"""
You are an expert CSS selector and HTML analysis assistant. Analyze this HTML and create precise selectors to extract the requested data.

**Data to Extract**: "{data_description}"

**HTML Content**:
```html
{html_sample}
```

**Your Task**: 
Create robust CSS selectors and extraction instructions for the requested data.

**Response Format** (return valid JSON only):
```json
{{
  "primary_selectors": [
    {{
      "selector": "css-selector-string",
      "attribute": "textContent|href|src|data-value|null",
      "description": "what this selector extracts",
      "confidence": 0.0-1.0,
      "multiple": true|false
    }}
  ],
  "backup_selectors": [
    {{
      "selector": "alternative-css-selector",
      "attribute": "textContent|href|src|data-value|null", 
      "description": "fallback option",
      "confidence": 0.0-1.0,
      "multiple": true|false
    }}
  ],
  "data_transformations": [
    {{
      "field": "field_name",
      "transform": "regex|int|float|strip|lower|upper",
      "pattern": "regex pattern if applicable",
      "description": "what transformation does"
    }}
  ],
  "extraction_strategy": {{
    "wait_for": "css-selector-to-wait-for-or-null",
    "scroll_required": true|false,
    "dynamic_content": true|false,
    "pagination": {{
      "has_pagination": true|false,
      "next_button_selector": "css-selector-or-null",
      "page_param": "url-parameter-name-or-null"
    }}
  }},
  "confidence_score": 0.0-1.0,
  "challenges": ["potential", "extraction", "challenges"],
  "recommendations": ["optimization", "suggestions"]
}}
```

**Guidelines**:
1. Use specific, robust CSS selectors
2. Prefer class names and IDs over tag names
3. Consider dynamic content and loading states
4. Provide fallback selectors for reliability
5. Account for data transformations needed
6. Be realistic about confidence scores
"""

    @staticmethod
    def create_api_analysis_prompt(
        api_response: str,
        user_intent: str,
    ) -> str:
        response_sample = api_response[:2000] + "..." if len(api_response) > 2000 else api_response
        
        return f"""
You are an expert API response analyst. Analyze this API response and determine how to extract the data that matches the user's intent.

**User Intent**: "{user_intent}"

**API Response**:
```json
{response_sample}
```

**Your Task**: 
Analyze the API response structure and create a data extraction plan.

**Response Format** (return valid JSON only):
```json
{{
  "data_found": true|false,
  "confidence_score": 0.0-1.0,
  "data_paths": [
    {{
      "json_path": "$.path.to.data",
      "description": "what data this path contains",
      "data_type": "string|number|array|object|boolean",
      "sample_value": "example of the actual value"
    }}
  ],
  "response_structure": {{
    "total_fields": 0,
    "nested_levels": 0,
    "array_fields": ["list", "of", "array", "fields"],
    "important_metadata": {{
      "pagination": true|false,
      "total_count": "path.to.total.count.or.null",
      "next_page": "path.to.next.page.or.null"
    }}
  }},
  "extraction_plan": {{
    "direct_mapping": {{
      "output_field_name": "json.path.to.source"
    }},
    "transformations": [
      {{
        "field": "field_name",
        "operation": "format|calculate|filter|aggregate",
        "description": "what transformation is needed"
      }}
    ]
  }},
  "quality_assessment": {{
    "data_completeness": 0.0-1.0,
    "data_relevance": 0.0-1.0,
    "structure_complexity": "simple|moderate|complex",
    "reliability_score": 0.0-1.0
  }},
  "recommendations": ["suggestions", "for", "optimization"]
}}
```

**Guidelines**:
1. Use JSONPath notation for data paths ($.path.to.data)
2. Identify all relevant data fields
3. Note any data transformations needed
4. Consider pagination and metadata
5. Assess data quality and completeness
6. Provide realistic confidence scores
"""

    @staticmethod
    def create_extraction_optimization_prompt(
        current_strategy: dict[str, Any],
        performance_data: dict[str, Any],
        errors: list[str],
    ) -> str:
        return f"""
You are an expert extraction optimization assistant. Analyze the current extraction strategy and performance data to suggest improvements.

**Current Strategy**:
```json
{json.dumps(current_strategy, indent=2)}
```

**Performance Data**:
```json
{json.dumps(performance_data, indent=2)}
```

**Recent Errors**:
{json.dumps(errors, indent=2)}

**Your Task**: 
Suggest optimizations to improve reliability, speed, and accuracy.

**Response Format** (return valid JSON only):
```json
{{
  "optimization_priority": "high|medium|low",
  "suggested_improvements": [
    {{
      "category": "selector|performance|reliability|caching",
      "suggestion": "specific improvement recommendation",
      "impact": "high|medium|low",
      "implementation_effort": "easy|moderate|hard"
    }}
  ],
  "alternative_strategy": {{
    "method": "api_proxy|html_scrape|hybrid",
    "reasoning": "why this alternative might work better",
    "confidence": 0.0-1.0
  }},
  "error_analysis": {{
    "root_causes": ["identified", "error", "causes"],
    "preventive_measures": ["suggestions", "to", "prevent", "errors"],
    "fallback_strategies": ["backup", "plans"]
  }},
  "performance_optimizations": {{
    "caching_improvements": "specific caching recommendations",
    "selector_optimizations": "more efficient selectors",
    "rate_limiting": "optimal request timing"
  }}
}}
```
"""