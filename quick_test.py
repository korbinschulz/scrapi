#!/usr/bin/env python3
"""Quick test of the improvements"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Test JSON key analyzer
from src.intelligence.json_analyzer import JSONKeyAnalyzer

# Sample CoinMarketCap-like response
sample_response = {
    "status": {"code": 200},
    "data": {
        "cryptoCurrencyList": [
            {
                "id": 1,
                "name": "Bitcoin",
                "symbol": "BTC",
                "cmcRank": 1,
                "quotes": {
                    "USD": {
                        "price": 67234.12,
                        "volume24h": 123456789,
                        "marketCap": 1324567890
                    }
                }
            },
            {
                "id": 2,
                "name": "Ethereum", 
                "symbol": "ETH",
                "cmcRank": 2,
                "quotes": {
                    "USD": {
                        "price": 3456.78,
                        "volume24h": 987654321,
                        "marketCap": 987654321
                    }
                }
            }
        ]
    }
}

def test_json_analyzer():
    print("🧪 Testing JSON Key Analyzer")
    print("="*50)
    
    analyzer = JSONKeyAnalyzer()
    schema = analyzer.analyze_json_response(sample_response, "https://api.coinmarketcap.com/test")
    
    print(f"📊 Schema Analysis:")
    print(f"   Total keys: {schema.total_keys}")
    print(f"   Max depth: {schema.max_depth}")
    print(f"   Arrays: {schema.array_count}")
    print(f"   Relevance: {schema.relevance_score:.1%}")
    
    print(f"\n🏷️  Semantic Categories:")
    for category, keys in schema.semantic_categories.items():
        print(f"   {category}: {keys}")
    
    print(f"\n🔍 Top Key Analyses:")
    for analysis in schema.key_analyses[:5]:
        print(f"   {analysis.key_path}: {analysis.value_type} = {analysis.sample_value}")
        if analysis.semantic_hints:
            print(f"      → Semantic: {analysis.semantic_hints}")
    
    # Test prompt generation
    print(f"\n📝 LLM Prompt Data:")
    prompt_data = analyzer.create_llm_prompt_data([schema], "cryptocurrency prices")
    print(prompt_data[:500] + "..." if len(prompt_data) > 500 else prompt_data)

if __name__ == "__main__":
    test_json_analyzer()