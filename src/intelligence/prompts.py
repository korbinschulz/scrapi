import json
from typing import Any


class PromptTemplates:
    
    @staticmethod
    def create_analysis_prompt(
        html_content: str,
        network_data: list[dict[str, Any]],
        user_intent: str,
        url: str,
    ) -> str:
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