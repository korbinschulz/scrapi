# Scrapi 🚀

**Scrapi** - Intelligent API generation from any website. Turn any webpage into a fully functional API with just a URL and a description of the data you want.

## Features

- 🎯 **Intelligent Data Extraction**: Automatically identifies and extracts data from websites
- 🔄 **Dual Mode Operation**: 
  - **API Proxy Mode**: Captures and replicates existing API calls
  - **HTML Scraper Mode**: Extracts data directly from rendered HTML
- 🤖 **AI-Powered Analysis**: Uses Google Gemini to understand your data requirements
- ⚡ **High Performance**: Async architecture with connection pooling
- 🔒 **Security Built-in**: Rate limiting, input validation, and sandboxed execution
- 📊 **Smart Caching**: Intelligent caching based on data volatility

## Quick Start

### Prerequisites

- Python 3.11+
- Google Gemini API key

### Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/scrapi.git
cd scrapi
```

2. Create and activate virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
playwright install chromium
```

4. Set up environment variables:
```bash
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### Running the Server

```bash
python -m src.server.app
```

The server will start on `http://localhost:8000`

### Basic Usage

```python
import httpx
import asyncio

async def generate_api():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/generate",
            json={
                "url": "https://weather.com",
                "data_description": "current temperature and weather conditions"
            }
        )
        result = response.json()
        print(f"API Endpoint: {result['endpoint_url']}")
        print(f"API Key: {result['api_key']}")

asyncio.run(generate_api())
```

## API Documentation

### Generate API Endpoint

**POST** `/generate`

Create a new API from a webpage.

**Request Body:**
```json
{
  "url": "https://example.com",
  "data_description": "Extract product prices and names",
  "output_format": "json",
  "refresh_interval": 300
}
```

**Response:**
```json
{
  "api_id": "abc123",
  "endpoint_url": "http://localhost:8000/api/abc123",
  "api_key": "your-api-key",
  "documentation": "http://localhost:8000/docs/abc123",
  "extraction_method": "api_proxy",
  "confidence_score": 0.85
}
```

### Use Generated API

**GET** `/api/{api_id}`

Headers:
- `X-API-Key: your-api-key`

Returns the extracted data in the requested format.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        FastAPI Server                        │
└────────────────┬────────────────────────────────────────────┘
                 │
┌────────────────▼────────────────────────────────────────────┐
│                   Orchestration Layer                        │
└────────────────┬────────────────────────────────────────────┘
                 │
     ┌───────────┼───────────┬──────────────┬────────────┐
     │           │           │              │            │
┌────▼───┐ ┌────▼───┐ ┌─────▼────┐ ┌──────▼─────┐ ┌────▼────┐
│Browser │ │Network │ │   HTML   │ │   Gemini   │ │   API   │
│Engine  │ │Monitor │ │ Extractor│ │ Analyzer  │ │Generator│
└────────┘ └────────┘ └──────────┘ └────────────┘ └─────────┘
```

## Project Structure

```
scrapi/
├── src/
│   ├── core/           # Core models and configuration
│   ├── browser/        # Playwright browser automation
│   ├── intelligence/   # AI-powered analysis (coming soon)
│   ├── api_generation/ # Dynamic API creation (coming soon)
│   ├── server/         # FastAPI application
│   └── utils/          # Helper utilities
├── tests/              # Test suite
├── examples/           # Usage examples
└── docs/               # Documentation
```

## Development

### Running Tests

```bash
pytest tests/ -v
```

### Code Quality

```bash
# Format code
black src/

# Lint
ruff check src/

# Type checking
mypy src/
```

## Configuration

Key environment variables:

- `GEMINI_API_KEY`: Your Google Gemini API key
- `BROWSER_HEADLESS`: Run browser in headless mode (default: true)
- `BROWSER_POOL_SIZE`: Number of browser instances (default: 5)
- `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR)
- `RATE_LIMIT_REQUESTS`: Max requests per period (default: 100)

See `.env.example` for all configuration options.

## Roadmap

- [x] Phase 1: Core browser automation and network capture
- [ ] Phase 2: Gemini AI integration for intelligent analysis
- [ ] Phase 3: Dynamic API generation and transformation
- [ ] Phase 4: Production features (caching, monitoring, scaling)

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

MIT License - see LICENSE file for details

## Disclaimer

Scrapi is designed for legitimate data extraction purposes. Always respect website terms of service and robots.txt files. Use responsibly and ethically.