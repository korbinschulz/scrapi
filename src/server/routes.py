import logging
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, HttpUrl

from src.core.models import AnalysisRequest

logger = logging.getLogger(__name__)

router = APIRouter()


class GenerateAPIRequest(BaseModel):
    url: HttpUrl = Field(..., description="The URL to analyze")
    data_description: str = Field(..., description="Description of the data to extract")
    output_format: str = Field(default="json", description="Output format (json, xml, csv)")
    refresh_interval: int | None = Field(None, description="Cache refresh interval in seconds")
    custom_headers: dict = Field(default_factory=dict, description="Custom headers for the request")


class GenerateAPIResponse(BaseModel):
    api_id: str
    endpoint_url: str
    api_key: str
    documentation: str
    example_request: dict
    example_response: dict
    rate_limits: dict
    extraction_method: str
    confidence_score: float
    created_at: datetime
    expires_at: datetime | None


@router.post("/generate", response_model=GenerateAPIResponse)
async def generate_api(
    request: GenerateAPIRequest,
    app_request: Request,
) -> GenerateAPIResponse:
    """
    Generate a new API from a web page.
    
    This endpoint analyzes the given URL and creates a custom API
    that extracts the requested data.
    """
    logger.info(f"Generating API for {request.url} - Intent: {request.data_description}")

    browser_pool = app_request.app.state.browser_pool
    settings = app_request.app.state.settings

    analysis_request = AnalysisRequest(
        url=str(request.url),
        data_description=request.data_description,
        output_format=request.output_format,
        refresh_interval=request.refresh_interval,
        custom_headers=request.custom_headers,
    )

    try:
        async with browser_pool.get_browser() as browser:
            page_data = await browser.load_and_capture(
                str(request.url),
                capture_network=True,
                capture_screenshot=False,
            )

            from src.browser.network_monitor import NetworkMonitor
            monitor = NetworkMonitor()
            monitor.exchanges = page_data.network_exchanges

            api_calls = monitor.get_api_calls()
            data_exchanges = monitor.get_data_exchanges()

            logger.info(f"Found {len(api_calls)} API calls and {len(data_exchanges)} data exchanges")

            api_id = secrets.token_urlsafe(16)
            api_key = secrets.token_urlsafe(32)

            extraction_method = "api_proxy" if api_calls else "html_scrape"
            confidence_score = 0.85 if api_calls else 0.65

            response = GenerateAPIResponse(
                api_id=api_id,
                endpoint_url=f"{settings.api_base_url}/api/{api_id}",
                api_key=api_key,
                documentation=f"{settings.api_base_url}/docs/{api_id}",
                example_request={
                    "method": "GET",
                    "url": f"{settings.api_base_url}/api/{api_id}",
                    "headers": {"X-API-Key": api_key},
                },
                example_response={
                    "status": "success",
                    "data": {"example": "This would contain the extracted data"},
                    "timestamp": datetime.now().isoformat(),
                },
                rate_limits={
                    "requests_per_hour": 1000,
                    "requests_per_minute": 60,
                },
                extraction_method=extraction_method,
                confidence_score=confidence_score,
                created_at=datetime.now(),
                expires_at=datetime.now() + timedelta(days=30) if not settings.is_production else None,
            )

            logger.info(f"Successfully generated API {api_id} using {extraction_method} method")
            return response

    except Exception as e:
        logger.error(f"Error generating API: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate API: {str(e)}")


@router.get("/api/{api_id}")
async def execute_generated_api(
    api_id: str,
    request: Request,
) -> dict:
    """
    Execute a generated API endpoint.
    
    This endpoint executes the generated API and returns the extracted data.
    """
    api_key = request.headers.get("X-API-Key")
    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    return {
        "status": "success",
        "api_id": api_id,
        "data": {
            "message": "This is a placeholder response",
            "info": "Full implementation will extract real data",
        },
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/docs/{api_id}")
async def get_api_documentation(api_id: str) -> dict:
    """
    Get documentation for a generated API.
    """
    return {
        "api_id": api_id,
        "title": f"Generated API {api_id}",
        "description": "Auto-generated API from web page",
        "endpoints": [
            {
                "path": f"/api/{api_id}",
                "method": "GET",
                "description": "Fetch extracted data",
                "parameters": [],
                "responses": {
                    "200": {"description": "Successful response with extracted data"},
                    "401": {"description": "Unauthorized - Invalid API key"},
                    "429": {"description": "Rate limit exceeded"},
                    "500": {"description": "Internal server error"},
                },
            }
        ],
        "authentication": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
        },
        "rate_limits": {
            "requests_per_hour": 1000,
            "requests_per_minute": 60,
        },
    }


@router.get("/apis")
async def list_apis(
    limit: int = 10,
    offset: int = 0,
) -> dict:
    """
    List all generated APIs.
    """
    return {
        "total": 0,
        "limit": limit,
        "offset": offset,
        "apis": [],
    }


@router.delete("/api/{api_id}")
async def delete_api(
    api_id: str,
    request: Request,
) -> dict:
    """
    Delete a generated API.
    """
    api_key = request.headers.get("X-API-Key")
    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    return {
        "status": "success",
        "message": f"API {api_id} deleted successfully",
    }
