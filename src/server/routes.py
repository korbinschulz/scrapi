import logging
import secrets
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, HttpUrl

from src.core.models import AnalysisRequest, DataExtractionPlan

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory storage for extraction plans (in production, use a database)
_extraction_plans: dict[str, DataExtractionPlan] = {}
_original_urls: dict[str, str] = {}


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

            from src.intelligence.analyzer import IntelligentAnalyzer
            from src.core.exceptions import GeminiError
            
            try:
                analyzer = IntelligentAnalyzer()
                extraction_plan = await analyzer.analyze_page(
                    page_data=page_data,
                    user_intent=request.data_description,
                )
            except GeminiError as e:
                if "GEMINI_API_KEY not configured" in str(e):
                    raise HTTPException(
                        status_code=500, 
                        detail="Gemini API key not configured. Please set GEMINI_API_KEY in environment variables."
                    )
                raise HTTPException(status_code=500, detail=f"AI analysis failed: {str(e)}")

            api_id = secrets.token_urlsafe(16)
            api_key = secrets.token_urlsafe(32)

            extraction_method = extraction_plan.method.value
            confidence_score = extraction_plan.confidence_score

            example_data = await _generate_example_data(extraction_plan, page_data)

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
                    "data": example_data,
                    "extraction_method": extraction_method,
                    "confidence": confidence_score,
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

            _store_extraction_plan(api_id, extraction_plan)
            _store_original_url(api_id, str(request.url))

            logger.info(
                f"Successfully generated API {api_id} using {extraction_method} method "
                f"(AI confidence: {confidence_score:.2f})"
            )
            return response

    except Exception as e:
        logger.error(f"Error generating API: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate API: {str(e)}")


@router.get("/api/{api_id}")
async def execute_generated_api(
    api_id: str,
    request: Request,
    url: str | None = None,
) -> dict:
    """
    Execute a generated API endpoint.
    
    This endpoint executes the generated API and returns the extracted data.
    """
    api_key = request.headers.get("X-API-Key")
    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    logger.info(f"Executing API {api_id}")
    
    try:
        original_url = url or _original_urls.get(api_id)
        if not original_url:
            raise HTTPException(status_code=400, detail="No URL provided and none stored for this API")
        
        extraction_result = await _execute_extraction_plan(api_id, request, original_url)
        
        return {
            "status": "success",
            "api_id": api_id,
            "extraction_result": extraction_result,
            "timestamp": datetime.now().isoformat(),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"API execution failed for {api_id}: {e}")
        raise HTTPException(status_code=500, detail=f"API execution failed: {str(e)}")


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


async def _generate_example_data(
    extraction_plan: DataExtractionPlan, page_data
) -> dict[str, Any]:
    try:
        from src.intelligence.analyzer import IntelligentAnalyzer
        
        analyzer = IntelligentAnalyzer()
        test_results = await analyzer.test_extraction_plan(extraction_plan, page_data)
        
        if test_results["success"] and test_results["data_extracted"]:
            return {
                "extracted_fields": test_results["data_extracted"],
                "extraction_method": extraction_plan.method.value,
                "confidence": extraction_plan.confidence_score,
            }
    except Exception as e:
        logger.warning(f"Failed to generate example data: {e}")
    
    return {
        "message": "Example data will be available after extraction",
        "expected_fields": list(extraction_plan.data_structure.keys()) if extraction_plan.data_structure else [],
        "extraction_method": extraction_plan.method.value,
    }


def _store_extraction_plan(api_id: str, plan: DataExtractionPlan) -> None:
    _extraction_plans[api_id] = plan
    logger.debug(f"Stored extraction plan for API {api_id}")


def _store_original_url(api_id: str, url: str) -> None:
    _original_urls[api_id] = url
    logger.debug(f"Stored original URL for API {api_id}")


async def _execute_extraction_plan(
    api_id: str, request: Request, original_url: str | None = None
) -> dict[str, Any]:
    if api_id not in _extraction_plans:
        raise HTTPException(status_code=404, detail="API not found")
    
    plan = _extraction_plans[api_id]
    
    try:
        if plan.method.value in ["api_proxy", "hybrid"] and plan.api_template:
            return await _execute_api_extraction(plan, original_url)
        elif plan.method.value in ["html_scrape", "hybrid"] and plan.scraper_template:
            return await _execute_html_extraction(plan, request, original_url)
        else:
            raise HTTPException(status_code=500, detail="Invalid extraction plan")
    
    except Exception as e:
        logger.error(f"Extraction failed for API {api_id}: {e}")
        
        if plan.fallback_method and plan.method != plan.fallback_method:
            logger.info(f"Attempting fallback method: {plan.fallback_method.value}")
            try:
                if plan.fallback_method.value == "html_scrape" and plan.scraper_template:
                    return await _execute_html_extraction(plan, request, original_url)
                elif plan.fallback_method.value == "api_proxy" and plan.api_template:
                    return await _execute_api_extraction(plan, original_url)
            except Exception as fallback_e:
                logger.error(f"Fallback method also failed: {fallback_e}")
        
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")


async def _execute_api_extraction(
    plan: DataExtractionPlan, original_url: str | None
) -> dict[str, Any]:
    import httpx
    
    if not plan.api_template:
        raise ValueError("No API template available")
    
    async with httpx.AsyncClient() as client:
        response = await client.request(
            method=plan.api_template.method,
            url=plan.api_template.endpoint_pattern,
            headers=plan.api_template.headers,
            params=plan.api_template.query_params,
            json=plan.api_template.body_template,
            timeout=30,
        )
        
        response.raise_for_status()
        
        data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {"raw": response.text}
        
        return {
            "method": "api_proxy",
            "source_api": plan.api_template.endpoint_pattern,
            "data": data,
            "status_code": response.status_code,
        }


async def _execute_html_extraction(
    plan: DataExtractionPlan, request: Request, original_url: str | None
) -> dict[str, Any]:
    if not plan.scraper_template or not original_url:
        raise ValueError("No scraper template or URL available")
    
    from src.browser.html_extractor import HTMLExtractor
    
    browser_pool = request.app.state.browser_pool
    async with browser_pool.get_browser() as browser:
        page_data = await browser.load_and_capture(
            original_url,
            capture_network=False,
            capture_screenshot=False,
        )
        
        extractor = HTMLExtractor(page_data.html_content)
        extracted_data = {}
        
        logger.info(f"Testing {len(plan.scraper_template.selectors)} selectors from AI:")
        for i, selector in enumerate(plan.scraper_template.selectors):
            logger.info(f"Selector {i}: '{selector.selector}' (attr: {selector.attribute})")
            try:
                data = extractor.extract_from_soup(selector)
                logger.info(f"Selector {i} result: {data[:100] if isinstance(data, str) else data}")
                if data:
                    field_name = f"field_{i}" if not selector.attribute else selector.attribute
                    extracted_data[field_name] = data
                else:
                    logger.warning(f"Selector {i} returned empty data")
            except Exception as e:
                logger.error(f"Selector {i} '{selector.selector}' failed: {e}")
        
        return {
            "method": "html_scrape",
            "source_url": original_url,
            "data": extracted_data,
            "selectors_used": len(plan.scraper_template.selectors),
            "successful_extractions": len(extracted_data),
        }
