#!/usr/bin/env python3
"""
Test script to verify the improved API endpoint selection.
This tests the new content validation pipeline.
"""

import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.browser.engine import BrowserEngine
from src.intelligence.analyzer import IntelligentAnalyzer
from src.intelligence.analyzer_v2 import ContentValidationAnalyzer
import logging

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def test_analyzer(url: str, intent: str):
    """Test both old and new analyzers to compare results."""
    print(f"\n{'='*60}")
    print(f"Testing: {url}")
    print(f"Intent: {intent}")
    print('='*60)
    
    try:
        # Step 1: Capture page data
        print("\n📡 Capturing page data...")
        browser = BrowserEngine()
        await browser.initialize()
        try:
            page_data = await browser.load_and_capture(url)
            print(f"✅ Captured {len(page_data.network_exchanges)} network requests")
            
            # Count API vs static assets
            api_count = sum(
                1 for ex in page_data.network_exchanges
                if ex.response and "json" in ex.response.headers.get("content-type", "").lower()
            )
            print(f"   - {api_count} potential API responses")
            print(f"   - {len(page_data.network_exchanges) - api_count} other resources")
        finally:
            await browser.close()
        
        # Step 2: Test new content validation analyzer
        print("\n🔬 Testing NEW Content Validation Analyzer...")
        validator = ContentValidationAnalyzer()
        new_plan = await validator.analyze_with_validation(page_data, intent)
        
        print(f"\n✨ New Analyzer Results:")
        print(f"   Method: {new_plan.method.value}")
        print(f"   Confidence: {new_plan.confidence_score:.1%}")
        if new_plan.api_endpoint:
            print(f"   API: {new_plan.api_endpoint[:80]}...")
        if new_plan.explanation:
            print(f"   Explanation: {new_plan.explanation}")
        
        # Step 3: Test traditional analyzer for comparison
        print("\n🔬 Testing TRADITIONAL Analyzer (for comparison)...")
        traditional = IntelligentAnalyzer()
        old_plan = await traditional.analyze_page(page_data, intent)
        
        print(f"\n📊 Traditional Analyzer Results:")
        print(f"   Method: {old_plan.method.value}")
        print(f"   Confidence: {old_plan.confidence_score:.1%}")
        if old_plan.api_endpoint:
            print(f"   API: {old_plan.api_endpoint[:80]}...")
        
        # Step 4: Compare results
        print(f"\n🎯 Comparison:")
        if new_plan.method == old_plan.method:
            print(f"   ⚠️  Both selected same method: {new_plan.method.value}")
        else:
            print(f"   ✅ Different methods selected:")
            print(f"      New: {new_plan.method.value} ({new_plan.confidence_score:.1%})")
            print(f"      Old: {old_plan.method.value} ({old_plan.confidence_score:.1%})")
        
        if new_plan.method == "api_proxy" and new_plan.api_endpoint:
            # Check if it's a static asset
            is_static = any(ext in new_plan.api_endpoint.lower() for ext in ['.css', '.js', '.png', '.jpg'])
            if is_static:
                print(f"   ❌ WARNING: New analyzer selected a static asset!")
            else:
                print(f"   ✅ New analyzer selected a data API")
        
        return new_plan
        
    except Exception as e:
        print(f"\n❌ Error during test: {e}")
        import traceback
        traceback.print_exc()
        return None


async def main():
    """Run tests on different websites."""
    
    test_cases = [
        # Test with CoinMarketCap which has proper JSON APIs
        {
            "url": "https://coinmarketcap.com/",
            "intent": "Get me the top cryptocurrencies and their prices",
        },
    ]
    
    print("🚀 Starting Enhanced API Discovery Tests")
    print("="*60)
    print("This test compares the NEW content validation pipeline")
    print("with the TRADITIONAL pattern matching approach.")
    print("="*60)
    
    for test in test_cases:
        result = await test_analyzer(test["url"], test["intent"])
        
        if result and result.method == "api_proxy":
            print(f"\n🔍 Detailed API Selection:")
            print(f"   Endpoint: {result.api_endpoint}")
            print(f"   This should contain actual {test['intent'].lower()}")
        
        print("\n" + "="*60)
    
    print("\n✅ Testing complete!")
    print("\nKey Improvements:")
    print("1. ✨ NEW analyzer validates actual content, not patterns")
    print("2. 🎯 Shows real data samples to AI for validation")
    print("3. 🔍 Multi-phase validation ensures correct API selection")
    print("4. 🛡️ Fallback to HTML scraping if no valid APIs found")


if __name__ == "__main__":
    asyncio.run(main())