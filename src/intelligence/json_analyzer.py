"""
JSON Key Analysis for Enhanced API Discovery
Recursively extracts keys and provides semantic context for better AI matching.
"""

import json
import logging
from typing import Any, Dict, List, Tuple, Set
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class KeyAnalysis:
    """Analysis of a JSON key with semantic information."""
    key_path: str
    value_type: str
    sample_value: Any
    is_array: bool
    array_length: int = 0
    semantic_hints: List[str] = None
    confidence: float = 0.0


@dataclass 
class JSONSchema:
    """Compact schema representation of JSON API response."""
    api_url: str
    total_keys: int
    max_depth: int
    array_count: int
    key_analyses: List[KeyAnalysis]
    semantic_categories: Dict[str, List[str]]  # "price_related": ["data.price", "items[].cost"]
    relevance_score: float = 0.0


class JSONKeyAnalyzer:
    """
    Analyzes JSON responses to extract key structure and semantic meaning.
    Much more efficient than sending full JSON to LLM.
    """
    
    def __init__(self):
        self.semantic_patterns = {
            "title": ["title", "name", "headline", "subject", "topic"],
            "price": ["price", "cost", "amount", "value", "usd", "btc", "eth"],
            "score": ["score", "points", "votes", "rating", "rank"],
            "user": ["user", "author", "creator", "by", "username"],
            "time": ["time", "date", "created", "updated", "timestamp"],
            "content": ["content", "description", "text", "body", "summary"],
            "id": ["id", "uuid", "key", "identifier"],
            "count": ["count", "total", "number", "qty", "quantity"],
            "url": ["url", "link", "href", "src"],
            "market": ["market", "cap", "volume", "supply", "circulation"]
        }
        
    def analyze_json_response(self, response_data: Dict[str, Any], api_url: str) -> JSONSchema:
        """
        Analyze JSON response and create compact schema representation.
        """
        try:
            key_analyses = []
            self._extract_keys_recursive(response_data, "", key_analyses)
            
            # Calculate stats
            total_keys = len(key_analyses)
            max_depth = max((path.count('.') for path in [ka.key_path for ka in key_analyses]), default=0)
            array_count = sum(1 for ka in key_analyses if ka.is_array)
            
            # Categorize keys by semantic meaning
            semantic_categories = self._categorize_keys(key_analyses)
            
            # Calculate relevance for this API
            relevance_score = self._calculate_relevance_score(key_analyses, semantic_categories)
            
            schema = JSONSchema(
                api_url=api_url,
                total_keys=total_keys,
                max_depth=max_depth,
                array_count=array_count,
                key_analyses=key_analyses[:20],  # Limit for efficiency
                semantic_categories=semantic_categories,
                relevance_score=relevance_score
            )
            
            logger.debug(f"Analyzed JSON from {api_url[:50]}...: {total_keys} keys, depth {max_depth}")
            return schema
            
        except Exception as e:
            logger.error(f"Failed to analyze JSON from {api_url}: {e}")
            return JSONSchema(
                api_url=api_url,
                total_keys=0,
                max_depth=0,
                array_count=0,
                key_analyses=[],
                semantic_categories={},
                relevance_score=0.0
            )
    
    def _extract_keys_recursive(
        self, 
        data: Any, 
        path: str, 
        results: List[KeyAnalysis],
        max_depth: int = 5,
        current_depth: int = 0
    ) -> None:
        """Recursively extract all keys with their types and sample values."""
        
        if current_depth > max_depth:
            return
            
        if isinstance(data, dict):
            for key, value in data.items():
                current_path = f"{path}.{key}" if path else key
                
                if isinstance(value, list) and len(value) > 0:
                    # Array field
                    key_analysis = KeyAnalysis(
                        key_path=current_path,
                        value_type=f"array[{len(value)}]",
                        sample_value=self._get_safe_sample(value[0]) if value else None,
                        is_array=True,
                        array_length=len(value),
                        semantic_hints=self._get_semantic_hints(key),
                        confidence=self._calculate_key_confidence(key, value)
                    )
                    results.append(key_analysis)
                    
                    # Analyze first array item structure
                    if value and isinstance(value[0], (dict, list)):
                        self._extract_keys_recursive(
                            value[0], 
                            f"{current_path}[]", 
                            results, 
                            max_depth, 
                            current_depth + 1
                        )
                        
                elif isinstance(value, dict):
                    # Nested object
                    key_analysis = KeyAnalysis(
                        key_path=current_path,
                        value_type="object",
                        sample_value=f"{{...{len(value)} fields...}}",
                        is_array=False,
                        semantic_hints=self._get_semantic_hints(key),
                        confidence=self._calculate_key_confidence(key, value)
                    )
                    results.append(key_analysis)
                    
                    # Recurse into object
                    self._extract_keys_recursive(
                        value, 
                        current_path, 
                        results, 
                        max_depth, 
                        current_depth + 1
                    )
                    
                else:
                    # Scalar value
                    key_analysis = KeyAnalysis(
                        key_path=current_path,
                        value_type=type(value).__name__,
                        sample_value=self._get_safe_sample(value),
                        is_array=False,
                        semantic_hints=self._get_semantic_hints(key),
                        confidence=self._calculate_key_confidence(key, value)
                    )
                    results.append(key_analysis)
                    
        elif isinstance(data, list) and len(data) > 0:
            # Top-level array
            path_with_index = f"{path}[]" if path else "[]"
            if isinstance(data[0], (dict, list)):
                self._extract_keys_recursive(
                    data[0], 
                    path_with_index, 
                    results, 
                    max_depth, 
                    current_depth + 1
                )
    
    def _get_safe_sample(self, value: Any, max_length: int = 100) -> Any:
        """Get a safe sample of the value for display."""
        if isinstance(value, str):
            return value[:max_length] + "..." if len(value) > max_length else value
        elif isinstance(value, (int, float, bool)):
            return value
        elif value is None:
            return None
        else:
            return str(value)[:max_length] + "..." if len(str(value)) > max_length else str(value)
    
    def _get_semantic_hints(self, key: str) -> List[str]:
        """Get semantic category hints for a key."""
        key_lower = key.lower()
        hints = []
        
        for category, patterns in self.semantic_patterns.items():
            if any(pattern in key_lower for pattern in patterns):
                hints.append(category)
        
        return hints
    
    def _calculate_key_confidence(self, key: str, value: Any) -> float:
        """Calculate confidence that this key contains meaningful data."""
        confidence = 0.5  # Base confidence
        
        # Boost for semantic matches
        semantic_hints = self._get_semantic_hints(key)
        if semantic_hints:
            confidence += 0.3
        
        # Boost for non-null, meaningful values
        if value is not None:
            confidence += 0.1
            
        # Boost for arrays (often contain main data)
        if isinstance(value, list) and len(value) > 0:
            confidence += 0.2
        
        # Penalize technical/metadata keys
        key_lower = key.lower()
        if any(tech in key_lower for tech in ["uuid", "timestamp", "version", "debug", "meta"]):
            confidence -= 0.2
            
        return max(0.0, min(1.0, confidence))
    
    def _categorize_keys(self, key_analyses: List[KeyAnalysis]) -> Dict[str, List[str]]:
        """Group keys by semantic categories."""
        categories = {}
        
        for analysis in key_analyses:
            for hint in analysis.semantic_hints or []:
                if hint not in categories:
                    categories[hint] = []
                categories[hint].append(analysis.key_path)
        
        return categories
    
    def _calculate_relevance_score(
        self, 
        key_analyses: List[KeyAnalysis], 
        categories: Dict[str, List[str]]
    ) -> float:
        """Calculate overall relevance score for the API."""
        score = 0.0
        
        # Higher score for more semantic categories
        score += len(categories) * 0.1
        
        # Higher score for data-rich keys
        data_keys = len([ka for ka in key_analyses if ka.is_array and ka.array_length > 0])
        score += data_keys * 0.2
        
        # Higher score for high-confidence keys
        avg_confidence = sum(ka.confidence for ka in key_analyses) / len(key_analyses) if key_analyses else 0
        score += avg_confidence * 0.5
        
        return min(1.0, score)
    
    def create_llm_prompt_data(self, schemas: List[JSONSchema], user_intent: str) -> str:
        """
        Create optimized prompt data showing key structures instead of full JSON.
        Much more efficient than sending full API responses.
        """
        prompt_data = []
        
        for i, schema in enumerate(schemas, 1):
            api_summary = {
                "api_number": i,
                "url": schema.api_url[:80] + "..." if len(schema.api_url) > 80 else schema.api_url,
                "structure_overview": {
                    "total_keys": schema.total_keys,
                    "depth": schema.max_depth,
                    "arrays": schema.array_count,
                    "relevance": f"{schema.relevance_score:.1%}"
                },
                "semantic_categories": schema.semantic_categories,
                "key_samples": {}
            }
            
            # Show top keys by confidence
            top_keys = sorted(schema.key_analyses, key=lambda x: x.confidence, reverse=True)[:10]
            for key_analysis in top_keys:
                api_summary["key_samples"][key_analysis.key_path] = {
                    "type": key_analysis.value_type,
                    "sample": key_analysis.sample_value,
                    "semantic": key_analysis.semantic_hints or [],
                    "confidence": f"{key_analysis.confidence:.1%}"
                }
            
            prompt_data.append(api_summary)
        
        return json.dumps(prompt_data, indent=2)


# Export the analyzer
__all__ = ['JSONKeyAnalyzer', 'JSONSchema', 'KeyAnalysis']