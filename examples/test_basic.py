import asyncio
import httpx
import json


async def test_scrapi():
    """
    Basic example of using Scrapi to generate an API from a website.
    """
    
    base_url = "http://localhost:8000"
    
    request_data = {
        "url": "https://example.com",
        "data_description": "Extract the main heading and page content",
        "output_format": "json"
    }
    
    async with httpx.AsyncClient() as client:
        print("🚀 Generating API from website...")
        print(f"URL: {request_data['url']}")
        print(f"Intent: {request_data['data_description']}")
        print()
        
        try:
            response = await client.post(
                f"{base_url}/generate",
                json=request_data,
                timeout=60.0
            )
            
            if response.status_code == 200:
                result = response.json()
                print("✅ API Generated Successfully!")
                print("-" * 50)
                print(f"API ID: {result['api_id']}")
                print(f"Endpoint: {result['endpoint_url']}")
                print(f"API Key: {result['api_key']}")
                print(f"Method: {result['extraction_method']}")
                print(f"Confidence: {result['confidence_score']:.2%}")
                print()
                print("📖 Documentation:")
                print(f"  {result['documentation']}")
                print()
                print("🔧 Example Request:")
                print(json.dumps(result['example_request'], indent=2))
                print()
                print("📊 Example Response:")
                print(json.dumps(result['example_response'], indent=2))
                
                print("\n" + "=" * 50)
                print("Testing the generated API...")
                print("=" * 50 + "\n")
                
                api_response = await client.get(
                    result['endpoint_url'],
                    headers={"X-API-Key": result['api_key']}
                )
                
                if api_response.status_code == 200:
                    api_data = api_response.json()
                    print("✅ API Call Successful!")
                    print(json.dumps(api_data, indent=2))
                else:
                    print(f"❌ API call failed: {api_response.status_code}")
                    print(api_response.text)
                    
            else:
                print(f"❌ Failed to generate API: {response.status_code}")
                print(response.text)
                
        except httpx.TimeoutException:
            print("❌ Request timed out. The server might be processing a complex page.")
        except Exception as e:
            print(f"❌ Error: {e}")


if __name__ == "__main__":
    print("=" * 50)
    print("Scrapi - Basic Example")
    print("=" * 50)
    print()
    print("Make sure the server is running:")
    print("  python -m src.server.app")
    print()
    print("=" * 50)
    print()
    
    asyncio.run(test_scrapi())