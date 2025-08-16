import json
import logging
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Page, Request, Response, Route

from src.core.models import NetworkExchange, NetworkRequest, NetworkResponse

logger = logging.getLogger(__name__)


class NetworkMonitor:
    def __init__(self):
        self.exchanges: list[NetworkExchange] = []
        self._request_map: dict[str, NetworkRequest] = {}
        
        # Real API patterns - be more selective
        self._api_patterns = [
            "/api/",
            "/v1/",
            "/v2/",
            "/v3/",
            "/graphql",
            "/gql/",
            "/query",
            "/data/",
            "/ajax/",
            "/rest/",
            "/rpc/",
            "/json/",
            "/fetch/",
            "/load/",
            "/get/",
            "/search/",
            ".json",  # Reddit uses .json endpoints
            "/svc/",  # Reddit service endpoints
            "/gateway.reddit.com/",  # Reddit gateway
        ]
        
        # Static asset patterns to exclude
        self._static_patterns = [
            ".css",
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".svg",
            ".ico",
            ".woff",
            ".woff2",
            ".ttf",
            ".eot",
            ".map",
            "/_next/static/",
            "/static/",
            "/assets/",
            "/dist/",
            "/build/",
        ]
        
        # Content types that indicate real data APIs
        self._api_content_types = [
            "application/json",
            "application/xml",
            "text/xml",
            "application/graphql",
            "application/x-ndjson",
            "text/plain",  # Sometimes APIs return plain text
        ]
        
        # Content types to exclude (static assets)
        self._static_content_types = [
            "text/css",
            "application/javascript",
            "text/javascript",
            "image/",
            "font/",
            "video/",
            "audio/",
        ]

    async def setup_interceptors(self, page: Page) -> list[NetworkExchange]:
        self.exchanges = []
        self._request_map = {}

        page.on("request", self._on_request)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_request_failed)

        await page.route("**/*", self._route_handler)

        return self.exchanges

    async def _route_handler(self, route: Route) -> None:
        await route.continue_()

    def _on_request(self, request: Request) -> None:
        try:
            url = request.url
            method = request.method
            headers = request.headers
            post_data = request.post_data

            network_request = NetworkRequest(
                url=url,
                method=method,
                headers=headers,
                body=post_data,
                timestamp=datetime.now(),
                resource_type=request.resource_type,
                request_id=self._generate_request_id(request),
            )

            self._request_map[network_request.request_id] = network_request

            logger.debug(f"Captured request: {method} {url}")
        except Exception as e:
            logger.error(f"Error capturing request: {e}")

    async def _on_response(self, response: Response) -> None:
        try:
            request_id = self._generate_request_id(response.request)
            network_request = self._request_map.get(request_id)

            if not network_request:
                logger.debug(f"No matching request found for response: {response.url}")
                return

            # Skip tracking/analytics endpoints
            url_lower = response.url.lower()
            if any(tracker in url_lower for tracker in ["/track", "/analytics", "/telemetry", "/logging", "/error-tracking"]):
                logger.debug(f"Skipping tracking endpoint: {response.url}")
                return

            try:
                body = await response.text()
            except Exception:
                try:
                    body = str(await response.body())
                except Exception:
                    body = ""
                    # Only warn for non-tracking endpoints
                    if not any(tracker in url_lower for tracker in ["/track", "/analytics"]):
                        logger.debug(f"Could not extract response body for {response.url}")

            network_response = NetworkResponse(
                status_code=response.status,
                headers=response.headers,
                body=body,
                request=network_request,
                timestamp=datetime.now(),
                mime_type=response.headers.get("content-type", ""),
                from_cache=response.from_service_worker,
            )

            is_api_call = self._is_api_call(network_request, network_response)
            contains_data = self._contains_data(network_response)

            exchange = NetworkExchange(
                request=network_request,
                response=network_response,
                is_api_call=is_api_call,
                contains_data=contains_data,
                data_confidence=self._calculate_confidence(network_response),
            )

            self.exchanges.append(exchange)
            
            # Log API calls with data
            if is_api_call and contains_data:
                logger.info(f"Found API with data: {response.url[:100]}")
            else:
                logger.debug(f"Captured response: {response.status} {response.url}")

        except Exception as e:
            logger.error(f"Error capturing response: {e}")

    def _on_request_failed(self, request: Request) -> None:
        try:
            request_id = self._generate_request_id(request)
            network_request = self._request_map.get(request_id)

            if network_request:
                exchange = NetworkExchange(
                    request=network_request,
                    response=None,
                    is_api_call=False,
                    contains_data=False,
                    data_confidence=0.0,
                )
                self.exchanges.append(exchange)
                logger.warning(f"Request failed: {request.url} - {request.failure}")

        except Exception as e:
            logger.error(f"Error handling failed request: {e}")

    def _generate_request_id(self, request: Request) -> str:
        return f"{request.method}_{request.url}_{id(request)}"

    def _is_api_call(self, request: NetworkRequest, response: NetworkResponse) -> bool:
        """Determine if this is a real API call (not static assets)."""
        url_lower = request.url.lower()
        
        # First, exclude static assets
        if self._is_static_asset(request, response):
            return False
        
        # Check if URL matches API patterns
        has_api_pattern = any(pattern in url_lower for pattern in self._api_patterns)
        
        # Check content type
        is_api_content = False
        if response.mime_type:
            mime_lower = response.mime_type.lower()
            is_api_content = any(api_type in mime_lower for api_type in self._api_content_types)
        
        # Check if response is JSON
        is_json = self._is_json_response(response.body)
        
        # Check for specific API indicators
        parsed = urlparse(request.url)
        has_api_extension = parsed.path.endswith((".json", ".xml", ".csv"))
        
        # Must have at least one strong indicator
        if is_json or is_api_content or has_api_extension:
            return True
        
        # If has API pattern and response looks like data
        if has_api_pattern and self._looks_like_api_data(response):
            return True
        
        return False
    
    def _is_static_asset(self, request: NetworkRequest, response: NetworkResponse) -> bool:
        """Check if this is a static asset (CSS, JS, images, etc)."""
        url_lower = request.url.lower()
        
        # Check URL patterns
        for pattern in self._static_patterns:
            if pattern in url_lower:
                return True
        
        # Check content type
        if response.mime_type:
            mime_lower = response.mime_type.lower()
            for static_type in self._static_content_types:
                if mime_lower.startswith(static_type):
                    return True
        
        # Check resource type from Playwright
        if request.resource_type in ["stylesheet", "script", "image", "font", "media"]:
            return True
        
        return False
    
    def _looks_like_api_data(self, response: NetworkResponse) -> bool:
        """Check if response looks like it contains structured data."""
        if not response.body or len(response.body) < 50:
            return False
        
        # Check for JSON structure
        if self._is_json_response(response.body):
            return True
        
        # Check for XML structure
        if response.body.strip().startswith("<") and "</" in response.body:
            return True
        
        # Check for CSV structure
        lines = response.body.split("\n")[:5]
        if len(lines) > 1 and all("," in line for line in lines[:2]):
            return True
        
        return False

    def _contains_data(self, response: NetworkResponse) -> bool:
        if not response.body:
            return False

        if len(response.body) < 50:
            return False

        if self._is_json_response(response.body):
            try:
                data = json.loads(response.body)
                if isinstance(data, (list, dict)):
                    return len(str(data)) > 100
            except Exception:
                pass

        return len(response.body) > 500

    def _calculate_confidence(self, response: NetworkResponse) -> float:
        confidence = 0.0

        if response.status_code == 200:
            confidence += 0.3

        if self._is_json_response(response.body):
            confidence += 0.3
            try:
                data = json.loads(response.body)
                if isinstance(data, dict) and len(data) > 3:
                    confidence += 0.2
                elif isinstance(data, list) and len(data) > 0:
                    confidence += 0.2
            except Exception:
                pass

        if response.mime_type and "json" in response.mime_type:
            confidence += 0.2

        return min(confidence, 1.0)

    def _is_json_response(self, body: str) -> bool:
        if not body:
            return False

        body = body.strip()
        if body.startswith(("{", "[")) and body.endswith(("}", "]")):
            try:
                json.loads(body)
                return True
            except Exception:
                pass

        return False

    def get_api_calls(self, exclude_static: bool = True) -> list[NetworkExchange]:
        """Get API calls, optionally excluding static assets."""
        api_calls = [ex for ex in self.exchanges if ex.is_api_call]
        
        if exclude_static:
            # Double-check to exclude any static assets that slipped through
            api_calls = [
                ex for ex in api_calls 
                if ex.response and not self._is_static_asset(ex.request, ex.response)
            ]
        
        return api_calls
    
    def get_real_api_calls(self) -> list[NetworkExchange]:
        """Get only real API calls with actual data (no static assets)."""
        return [
            ex for ex in self.exchanges 
            if ex.is_api_call 
            and ex.contains_data 
            and ex.response 
            and ex.response.status_code == 200
            and not self._is_static_asset(ex.request, ex.response)
        ]

    def get_data_exchanges(self) -> list[NetworkExchange]:
        return [ex for ex in self.exchanges if ex.contains_data]

    def get_high_confidence_exchanges(self, min_confidence: float = 0.7) -> list[NetworkExchange]:
        return [ex for ex in self.exchanges if ex.data_confidence >= min_confidence]

    def find_exchanges_by_pattern(self, pattern: str) -> list[NetworkExchange]:
        return [ex for ex in self.exchanges if pattern in ex.request.url]

    def get_exchange_summary(self) -> dict[str, Any]:
        return {
            "total_requests": len(self.exchanges),
            "successful_responses": len([ex for ex in self.exchanges if ex.response and ex.response.status_code < 400]),
            "failed_requests": len([ex for ex in self.exchanges if not ex.response]),
            "api_calls": len(self.get_api_calls()),
            "data_exchanges": len(self.get_data_exchanges()),
            "high_confidence": len(self.get_high_confidence_exchanges()),
        }
