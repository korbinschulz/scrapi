import asyncio
import httpx
import json


async def test_ai_powered_scrapi():
    """
    Advanced example showcasing AI-powered data extraction.
    """

    base_url = "http://localhost:8000"

    test_cases = [
        # {
        #     "name": "Pump.fun",
        #     "url": "https://pump.fun/board",
        #     "data_description": "Extract the trending coins, be sure to include their market cap!",
        # },
        {
            "name": "Hacker News Front Page",
            "url": "https://news.ycombinator.com",
            "data_description": "Extract the top 10 stories from the front page",
        },
        # {
        #     "name": "Wikipedia Article",
        #     "url": "https://en.wikipedia.org/wiki/Artificial_intelligence",
        #     "data_description": "Extract the article title and a brief summary with notable information",
        # },
    ]

    async with httpx.AsyncClient(timeout=120.0) as client:
        for i, test_case in enumerate(test_cases, 1):
            print(f"\n{'='*60}")
            print(f"Test {i}/{len(test_cases)}: {test_case['name']}")
            print(f"{'='*60}")
            print(f"URL: {test_case['url']}")
            print(f"Intent: {test_case['data_description']}")
            print()

            try:
                print("🤖 Generating AI-powered API...")

                generation_response = await client.post(
                    f"{base_url}/generate",
                    json={
                        "url": test_case["url"],
                        "data_description": test_case["data_description"],
                        "output_format": "json"
                    }
                )

                if generation_response.status_code == 200:
                    result = generation_response.json()

                    print("✅ API Generated Successfully!")
                    print("-" * 40)
                    print(f"API ID: {result['api_id']}")
                    print(f"Endpoint: {result['endpoint_url']}")
                    print(f"Method: {result['extraction_method']}")
                    print(f"AI Confidence: {result['confidence_score']:.1%}")
                    print()

                    print("📊 Example Response Preview:")
                    example_data = result['example_response'].get('data', {})
                    if isinstance(example_data, dict):
                        for key, value in list(example_data.items())[:3]:
                            preview = str(value)[
                                :100] + "..." if len(str(value)) > 100 else str(value)
                            print(f"  {key}: {preview}")
                    print()

                    print("🔧 Testing the Generated API...")

                    api_response = await client.get(
                        result['endpoint_url'],
                        headers={"X-API-Key": result['api_key']},
                        params={"url": test_case["url"]}
                    )

                    if api_response.status_code == 200:
                        api_data = api_response.json()
                        extraction_result = api_data.get(
                            'extraction_result', {})

                        print("✅ API Execution Successful!")
                        print(
                            f"Method Used: {extraction_result.get('method', 'unknown')}")

                        extracted_data = extraction_result.get('data', {})
                        if extracted_data:
                            print("📋 Extracted Data:")
                            print(json.dumps(extracted_data, indent=2)
                                  [:500] + "...")
                        else:
                            print(
                                "⚠️  No data extracted (this might be expected for some sites)")

                    else:
                        print(
                            f"❌ API execution failed: {api_response.status_code}")
                        print(api_response.text[:200])

                else:
                    print(
                        f"❌ Failed to generate API: {generation_response.status_code}")
                    print(generation_response.text)

            except httpx.TimeoutException:
                print(
                    "❌ Request timed out. The AI analysis might take longer for complex sites.")
            except Exception as e:
                print(f"❌ Error: {e}")

            if i < len(test_cases):
                print("\n⏳ Waiting 3 seconds before next test...")
                await asyncio.sleep(3)

    print(f"\n{'='*60}")
    print("🎉 AI Integration Testing Complete!")
    print(f"{'='*60}")
    print()
    print("What just happened:")
    print("1. 🤖 Scrapi used Google Gemini AI to analyze each website")
    print("2. 🧠 AI determined the best extraction method (API vs HTML scraping)")
    print("3. 🎯 AI identified specific selectors and data patterns")
    print("4. ⚡ Generated custom APIs that can extract the requested data")
    print("5. 🔄 Provided fallback strategies for reliability")
    print()
    print("This demonstrates Scrapi's ability to intelligently understand")
    print("any website and create APIs that extract exactly what you need!")


async def test_ai_analysis_details():
    """
    Test the AI analysis components directly.
    """
    print("\n" + "="*60)
    print("🧪 Testing AI Analysis Components")
    print("="*60)

    try:
        from src.intelligence.analyzer import IntelligentAnalyzer
        from src.intelligence.gemini_client import GeminiClient

        print("✅ AI components imported successfully")

        client = GeminiClient()
        print(f"✅ Gemini client configured: {client.get_model_info()}")

        analyzer = IntelligentAnalyzer()
        print(f"✅ Analyzer configured: {analyzer.get_analysis_stats()}")

    except Exception as e:
        print(f"❌ AI component test failed: {e}")
        print("Make sure your GEMINI_API_KEY is set in the .env file")


if __name__ == "__main__":
    print("="*60)
    print("🚀 Scrapi AI Integration Test")
    print("="*60)
    print()
    print("This test demonstrates Scrapi's AI-powered capabilities:")
    print("• Intelligent website analysis using Google Gemini")
    print("• Smart extraction method selection")
    print("• Automatic selector generation")
    print("• Fallback strategies for reliability")
    print()
    print("Make sure:")
    print("1. Server is running: python run.py")
    print("2. GEMINI_API_KEY is set in .env file")
    print("3. Internet connection is available")
    print()
    print("="*60)

    asyncio.run(test_ai_analysis_details())
    asyncio.run(test_ai_powered_scrapi())
