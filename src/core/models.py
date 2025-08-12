from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class ExtractionMethod(Enum):
    API_PROXY = "api_proxy"
    HTML_SCRAPE = "html_scrape"
    HYBRID = "hybrid"


@dataclass
class ViewportSize:
    width: int = 1920
    height: int = 1080


@dataclass
class BrowserConfig:
    headless: bool = True
    timeout: int = 30000
    viewport: ViewportSize = field(default_factory=ViewportSize)
    user_agent: str | None = None
    executable_path: str | None = None
    args: list[str] = field(default_factory=list)
    ignore_https_errors: bool = True
    handle_sigint: bool = True
    handle_sigterm: bool = True
    handle_sighup: bool = True


@dataclass
class NetworkRequest:
    url: str
    method: str
    headers: dict[str, str]
    body: str | None = None
    timestamp: datetime = field(default_factory=datetime.now)
    resource_type: str | None = None
    request_id: str | None = None


@dataclass
class NetworkResponse:
    status_code: int
    headers: dict[str, str]
    body: str
    request: NetworkRequest
    timestamp: datetime = field(default_factory=datetime.now)
    mime_type: str | None = None
    from_cache: bool = False


@dataclass
class NetworkExchange:
    request: NetworkRequest
    response: NetworkResponse | None = None
    is_api_call: bool = False
    contains_data: bool = False
    data_confidence: float = 0.0


@dataclass
class AnalysisRequest:
    url: str
    data_description: str
    output_format: str = "json"
    refresh_interval: int | None = None
    max_wait_time: int = 30000
    follow_redirects: bool = True
    custom_headers: dict[str, str] = field(default_factory=dict)


@dataclass
class PageData:
    url: str
    final_url: str
    html_content: str
    network_exchanges: list[NetworkExchange]
    cookies: dict[str, str]
    local_storage: dict[str, str]
    session_storage: dict[str, str]
    rendered_at: datetime
    load_time_ms: int
    javascript_enabled: bool = True
    screenshot: bytes | None = None


@dataclass
class DataSelector:
    selector: str
    selector_type: str  # css, xpath, text
    attribute: str | None = None
    transform: str | None = None
    multiple: bool = False


@dataclass
class APITemplate:
    endpoint_pattern: str
    method: str
    headers: dict[str, str]
    query_params: dict[str, Any]
    body_template: dict[str, Any] | None = None
    auth_type: str | None = None
    auth_config: dict[str, str] | None = None


@dataclass
class ScraperTemplate:
    selectors: list[DataSelector]
    wait_for: str | None = None
    scroll_to_load: bool = False
    pagination: dict[str, Any] | None = None


@dataclass
class DataExtractionPlan:
    method: ExtractionMethod
    confidence_score: float
    api_endpoint: str | None = None
    api_template: APITemplate | None = None
    scraper_template: ScraperTemplate | None = None
    data_structure: dict[str, str] = field(default_factory=dict)
    explanation: str = ""
    fallback_method: ExtractionMethod | None = None


@dataclass
class RateLimitConfig:
    requests_per_hour: int = 1000
    requests_per_minute: int = 60
    burst_size: int = 10


@dataclass
class GeneratedAPI:
    api_id: str
    endpoint_id: str
    url_pattern: str
    method: str = "GET"
    headers_required: dict[str, str] = field(default_factory=dict)
    query_params: list[str] = field(default_factory=list)
    response_schema: dict[str, Any] = field(default_factory=dict)
    extraction_method: ExtractionMethod = ExtractionMethod.API_PROXY
    cache_ttl: int = 300
    rate_limits: RateLimitConfig = field(default_factory=RateLimitConfig)
    created_at: datetime = field(default_factory=datetime.now)
    last_accessed: datetime | None = None
    access_count: int = 0


@dataclass
class GeneratedAPIResponse:
    api_id: str
    endpoint_url: str
    api_key: str
    documentation: str
    example_request: dict[str, Any]
    example_response: dict[str, Any]
    rate_limits: RateLimitConfig
    extraction_method: str
    confidence_score: float
    created_at: datetime
    expires_at: datetime | None = None


@dataclass
class CacheEntry:
    key: str
    value: Any
    created_at: datetime
    expires_at: datetime
    hit_count: int = 0
    last_accessed: datetime | None = None


@dataclass
class ErrorDetail:
    error_type: str
    message: str
    details: dict[str, Any] | None = None
    timestamp: datetime = field(default_factory=datetime.now)
    traceback: str | None = None


@dataclass
class TransformFunction:
    name: str
    code: str
    input_type: str
    output_type: str
    description: str = ""


@dataclass
class QueryParam:
    name: str
    param_type: str
    required: bool = False
    default_value: Any | None = None
    description: str = ""


@dataclass
class ReplicableRequest:
    url: str
    method: str
    headers: dict[str, str]
    params: dict[str, str]
    data: Any | None = None
    json_data: dict[str, Any] | None = None
    cookies: dict[str, str] | None = None
    timeout: int = 30
    follow_redirects: bool = True
