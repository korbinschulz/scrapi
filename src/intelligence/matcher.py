import json
import logging
from typing import Any

from src.core.exceptions import DataMatchingError
from src.core.models import (
    APITemplate,
    DataExtractionPlan,
    DataSelector,
    ExtractionMethod,
    NetworkExchange,
    ScraperTemplate,
)

logger = logging.getLogger(__name__)


class DataMatcher:
    def __init__(self):
        self.confidence_threshold = 0.6

    def process_gemini_analysis(
        self,
        gemini_response: dict[str, Any],
        network_exchanges: list[NetworkExchange],
        user_intent: str,
    ) -> DataExtractionPlan:
        try:
            extraction_method = self._parse_extraction_method(
                gemini_response.get("extraction_method", "html_scrape")
            )
            
            confidence_score = float(gemini_response.get("confidence_score", 0.0))
            
            api_template = None
            scraper_template = None
            
            if extraction_method in [ExtractionMethod.API_PROXY, ExtractionMethod.HYBRID]:
                api_template = self._create_api_template(
                    gemini_response.get("api_analysis", {}),
                    network_exchanges,
                )
            
            if extraction_method in [ExtractionMethod.HTML_SCRAPE, ExtractionMethod.HYBRID]:
                scraper_template = self._create_scraper_template(
                    gemini_response.get("html_analysis", {})
                )
            
            fallback_method = self._determine_fallback_method(extraction_method)
            
            plan = DataExtractionPlan(
                method=extraction_method,
                confidence_score=confidence_score,
                api_template=api_template,
                scraper_template=scraper_template,
                explanation=gemini_response.get("reasoning", "AI analysis completed"),
                fallback_method=fallback_method,
                data_structure=self._extract_data_schema(
                    gemini_response.get("recommended_strategy", {})
                ),
            )
            
            logger.info(
                f"Created extraction plan: {extraction_method.value} "
                f"(confidence: {confidence_score:.2f})"
            )
            
            return plan
            
        except Exception as e:
            logger.error(f"Error processing Gemini analysis: {e}")
            raise DataMatchingError(
                f"Failed to process AI analysis: {str(e)}",
                intent=user_intent,
                details={"gemini_response": gemini_response},
            )

    def _parse_extraction_method(self, method_str: str) -> ExtractionMethod:
        method_map = {
            "api_proxy": ExtractionMethod.API_PROXY,
            "html_scrape": ExtractionMethod.HTML_SCRAPE,
            "hybrid": ExtractionMethod.HYBRID,
        }
        
        return method_map.get(method_str.lower(), ExtractionMethod.HTML_SCRAPE)

    def _create_api_template(
        self,
        api_analysis: dict[str, Any],
        network_exchanges: list[NetworkExchange],
    ) -> APITemplate | None:
        best_endpoint = api_analysis.get("best_api_endpoint")
        if not best_endpoint:
            return None
        
        matching_exchange = self._find_matching_exchange(best_endpoint, network_exchanges)
        if not matching_exchange:
            logger.warning(f"No matching network exchange found for endpoint: {best_endpoint}")
            return None
        
        request = matching_exchange.request
        
        template = APITemplate(
            endpoint_pattern=request.url,
            method=request.method,
            headers=self._filter_headers(request.headers),
            query_params=api_analysis.get("query_parameters", {}),
            body_template=self._extract_body_template(request.body),
            auth_type=self._detect_auth_type(request.headers),
        )
        
        logger.debug(f"Created API template for: {best_endpoint}")
        return template

    def _create_scraper_template(
        self, html_analysis: dict[str, Any]
    ) -> ScraperTemplate | None:
        css_selectors = html_analysis.get("css_selectors", [])
        if not css_selectors:
            return None
        
        selectors = []
        for selector_str in css_selectors:
            if isinstance(selector_str, str):
                selectors.append(
                    DataSelector(
                        selector=selector_str,
                        selector_type="css",
                        multiple=self._should_be_multiple(selector_str),
                    )
                )
        
        template = ScraperTemplate(
            selectors=selectors,
            wait_for=self._determine_wait_condition(html_analysis),
            scroll_to_load=html_analysis.get("requires_scrolling", False),
        )
        
        logger.debug(f"Created scraper template with {len(selectors)} selectors")
        return template

    def _find_matching_exchange(
        self, endpoint: str, exchanges: list[NetworkExchange]
    ) -> NetworkExchange | None:
        for exchange in exchanges:
            if exchange.request.url == endpoint:
                return exchange
            if endpoint in exchange.request.url and exchange.is_api_call:
                return exchange
        return None

    def _filter_headers(self, headers: dict[str, str]) -> dict[str, str]:
        essential_headers = {}
        
        keep_headers = [
            "authorization",
            "x-api-key",
            "x-auth-token", 
            "content-type",
            "accept",
            "user-agent",
        ]
        
        for key, value in headers.items():
            if key.lower() in keep_headers:
                essential_headers[key] = value
            elif key.lower().startswith(("x-", "api-")):
                essential_headers[key] = value
        
        return essential_headers

    def _extract_body_template(self, body: str | None) -> dict[str, Any] | None:
        if not body:
            return None
        
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return None

    def _detect_auth_type(self, headers: dict[str, str]) -> str | None:
        auth_header = headers.get("Authorization", "")
        
        if auth_header.startswith("Bearer "):
            return "bearer"
        elif auth_header.startswith("Basic "):
            return "basic"
        elif any(key.lower() in ["x-api-key", "api-key"] for key in headers):
            return "api_key"
        
        return None

    def _should_be_multiple(self, selector: str) -> bool:
        multiple_indicators = [
            "item",
            "card",
            "row",
            "entry",
            "product",
            "result",
            "list",
        ]
        
        selector_lower = selector.lower()
        return any(indicator in selector_lower for indicator in multiple_indicators)

    def _determine_wait_condition(self, html_analysis: dict[str, Any]) -> str | None:
        if html_analysis.get("dynamic_content", False):
            return ".content-loaded, [data-loaded='true'], .loaded"
        return None

    def _determine_fallback_method(
        self, primary_method: ExtractionMethod
    ) -> ExtractionMethod | None:
        fallback_map = {
            ExtractionMethod.API_PROXY: ExtractionMethod.HTML_SCRAPE,
            ExtractionMethod.HTML_SCRAPE: ExtractionMethod.API_PROXY,
            ExtractionMethod.HYBRID: ExtractionMethod.HTML_SCRAPE,
        }
        
        return fallback_map.get(primary_method)

    def _extract_data_schema(self, strategy: dict[str, Any]) -> dict[str, str]:
        data_schema = strategy.get("data_schema", {})
        
        if isinstance(data_schema, dict):
            return {str(k): str(v) for k, v in data_schema.items()}
        
        return {}

    def create_selector_plan(
        self, selector_response: dict[str, Any]
    ) -> ScraperTemplate:
        primary_selectors = selector_response.get("primary_selectors", [])
        backup_selectors = selector_response.get("backup_selectors", [])
        
        all_selectors = []
        
        for selector_data in primary_selectors + backup_selectors:
            if isinstance(selector_data, dict):
                all_selectors.append(
                    DataSelector(
                        selector=selector_data.get("selector", ""),
                        selector_type="css",
                        attribute=selector_data.get("attribute"),
                        multiple=selector_data.get("multiple", False),
                    )
                )
        
        strategy = selector_response.get("extraction_strategy", {})
        
        template = ScraperTemplate(
            selectors=all_selectors,
            wait_for=strategy.get("wait_for"),
            scroll_to_load=strategy.get("scroll_required", False),
            pagination=strategy.get("pagination") if strategy.get("pagination", {}).get("has_pagination") else None,
        )
        
        logger.info(f"Created detailed selector plan with {len(all_selectors)} selectors")
        return template

    def analyze_api_response_data(
        self, analysis_response: dict[str, Any]
    ) -> dict[str, Any]:
        data_paths = analysis_response.get("data_paths", [])
        extraction_plan = analysis_response.get("extraction_plan", {})
        
        field_mapping = {}
        transformations = []
        
        for path_info in data_paths:
            if isinstance(path_info, dict):
                json_path = path_info.get("json_path", "")
                description = path_info.get("description", "")
                
                field_name = description.split()[0].lower() if description else "data"
                field_mapping[field_name] = json_path
        
        for transform in extraction_plan.get("transformations", []):
            if isinstance(transform, dict):
                transformations.append(transform)
        
        return {
            "field_mapping": field_mapping,
            "transformations": transformations,
            "confidence": analysis_response.get("confidence_score", 0.0),
            "data_found": analysis_response.get("data_found", False),
        }