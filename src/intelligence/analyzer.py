import logging
from typing import Any

from src.core.exceptions import AnalysisError, GeminiError
from src.core.models import DataExtractionPlan, NetworkExchange, PageData, DataSelector, ExtractionMethod, ScraperTemplate
from src.intelligence.gemini_client import GeminiClient
from src.intelligence.matcher import DataMatcher

logger = logging.getLogger(__name__)


class IntelligentAnalyzer:
    def __init__(self):
        self.gemini_client = GeminiClient()
        self.data_matcher = DataMatcher()
        self.fallback_enabled = True

    async def analyze_page(
        self,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        """Enhanced analysis with content validation for API discovery."""
        logger.info(f"Starting intelligent analysis for: {page_data.url}")
        
        # First, try the new content validation pipeline for API discovery
        # This will give us much better accuracy for API proxy generation
        try:
            from src.intelligence.analyzer_v2 import ContentValidationAnalyzer
            
            # Check if we have API responses that might contain the data
            has_api_responses = any(
                ex.response and 
                ex.response.status_code == 200 and
                "json" in ex.response.headers.get("content-type", "").lower()
                for ex in page_data.network_exchanges
            )
            
            if has_api_responses:
                logger.info("Found API responses - using enhanced content validation pipeline")
                validator = ContentValidationAnalyzer()
                plan = await validator.analyze_with_validation(page_data, user_intent)
                
                # If we found a valid API with high confidence, use it
                if plan.method == ExtractionMethod.API_PROXY and plan.confidence_score > 0.7:
                    logger.info(f"✅ Content validation found API with {plan.confidence_score:.1%} confidence")
                    return plan
                else:
                    logger.info("Content validation didn't find suitable API, trying traditional analysis")
            
        except Exception as e:
            logger.warning(f"Enhanced validation failed, falling back to traditional analysis: {e}")
        
        # Fallback to original two-phase analysis for HTML scraping
        try:
            # PHASE 1: Find the actual data in the HTML
            logger.info("Phase 1: Analyzing HTML to identify target data")
            html_data = await self._phase1_find_data_in_html(page_data, user_intent)
            
            # Even if no data found in HTML, check APIs (might be JS-rendered site)
            if not html_data or not html_data.get("data_found"):
                logger.warning("No data found in HTML - checking if this is a JavaScript-rendered site")
                
                # Create a placeholder for JavaScript-rendered indication
                html_data = {
                    "data_found": False,
                    "javascript_rendered": True,
                    "summary": "Page appears to load content dynamically via JavaScript",
                    "extracted_data": {},
                }
            else:
                logger.info(f"Phase 1 complete: Found data - {html_data.get('summary', 'No summary')}")
            
            # PHASE 2: Always check APIs, especially for JS-rendered sites
            logger.info("Phase 2: Searching for matching API endpoints")
            api_match = await self._phase2_match_data_to_apis(page_data, html_data, user_intent)
            
            # Create extraction plan based on results
            plan = self._create_extraction_plan(html_data, api_match, page_data, user_intent)
            
            logger.info(
                f"Analysis complete - Method: {plan.method.value}, "
                f"Confidence: {plan.confidence_score:.2f}"
            )
            
            return plan
            
        except GeminiError as e:
            logger.error(f"Gemini API error during analysis: {e}")
            
            if self.fallback_enabled:
                logger.info("Falling back to heuristic analysis")
                return self._create_fallback_plan(page_data, user_intent)
            
            raise AnalysisError(f"AI analysis failed: {str(e)}")
        
        except Exception as e:
            logger.error(f"Unexpected error during analysis: {e}")
            
            if self.fallback_enabled:
                return self._create_fallback_plan(page_data, user_intent)
            
            raise AnalysisError(f"Analysis failed: {str(e)}")

    async def _enhance_plan_with_detailed_analysis(
        self,
        plan: DataExtractionPlan,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        try:
            if plan.method.value in ["html_scrape", "hybrid"]:
                plan = await self._enhance_scraper_plan(plan, page_data, user_intent)
            
            if plan.method.value in ["api_proxy", "hybrid"]:
                plan = await self._enhance_api_plan(plan, page_data, user_intent)
            
            return plan
            
        except Exception as e:
            logger.warning(f"Failed to enhance plan with detailed analysis: {e}")
            return plan

    async def _enhance_scraper_plan(
        self,
        plan: DataExtractionPlan,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        try:
            selector_response = await self.gemini_client.extract_data_selectors(
                html_content=page_data.html_content,
                data_description=user_intent,
            )
            
            enhanced_template = self.data_matcher.create_selector_plan(selector_response)
            
            if enhanced_template.selectors:
                plan.scraper_template = enhanced_template
                logger.debug("Enhanced scraper plan with detailed selectors")
            
            return plan
            
        except Exception as e:
            logger.warning(f"Failed to enhance scraper plan: {e}")
            return plan

    async def _enhance_api_plan(
        self,
        plan: DataExtractionPlan,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        if not plan.api_template:
            return plan
        
        try:
            best_exchange = self._find_best_api_exchange(page_data.network_exchanges)
            if not best_exchange or not best_exchange.response:
                return plan
            
            response_analysis = await self.gemini_client.analyze_api_response(
                api_response=best_exchange.response.body,
                user_intent=user_intent,
            )
            
            analysis_data = self.data_matcher.analyze_api_response_data(response_analysis)
            
            if analysis_data["data_found"] and analysis_data["confidence"] > 0.5:
                plan.data_structure.update(analysis_data["field_mapping"])
                logger.debug("Enhanced API plan with response analysis")
            
            return plan
            
        except Exception as e:
            logger.warning(f"Failed to enhance API plan: {e}")
            return plan

    async def _phase1_find_data_in_html(
        self,
        page_data: PageData,
        user_intent: str,
    ) -> dict[str, Any]:
        """Phase 1: Find the actual data in the HTML that matches user intent."""
        try:
            # Use Gemini to find specific data in HTML
            html_analysis = await self.gemini_client.find_data_in_html(
                html_content=page_data.html_content[:15000],  # Limit HTML size
                user_intent=user_intent,
                url=page_data.url,
            )
            
            return html_analysis
            
        except Exception as e:
            logger.error(f"Phase 1 HTML analysis failed: {e}")
            return {"data_found": False, "error": str(e)}
    
    async def _phase2_match_data_to_apis(
        self,
        page_data: PageData,
        html_data: dict[str, Any],
        user_intent: str,
    ) -> dict[str, Any] | None:
        """Phase 2: Check if any API response contains the requested data."""
        try:
            # Get only real API calls (exclude static assets)
            from src.browser.network_monitor import NetworkMonitor
            monitor = NetworkMonitor()
            monitor.exchanges = page_data.network_exchanges
            real_api_calls = monitor.get_real_api_calls()
            
            if not real_api_calls:
                logger.info("No real API calls found in network traffic")
                # Log what we did capture for debugging
                all_exchanges = page_data.network_exchanges
                logger.debug(f"Total network exchanges captured: {len(all_exchanges)}")
                if all_exchanges:
                    logger.debug("Sample URLs captured:")
                    for ex in all_exchanges[:5]:
                        logger.debug(f"  - {ex.request.url[:100]}")
                return None
            
            logger.info(f"Found {len(real_api_calls)} real API calls to analyze:")
            for api_call in real_api_calls[:5]:  # Log first 5
                logger.info(f"  - {api_call.request.url[:100]}")
            
            # For JS-rendered sites, modify the matching strategy
            if html_data.get("javascript_rendered"):
                logger.info("Using direct API content analysis for JavaScript-rendered site")
            
            # Prepare API data for analysis
            api_data = self._prepare_api_data_for_matching(real_api_calls)
            
            # Use Gemini to match HTML data to API responses
            api_match = await self.gemini_client.match_data_to_apis(
                html_data=html_data,
                api_data=api_data,
                user_intent=user_intent,
            )
            
            if api_match and api_match.get("match_found"):
                # Find the actual exchange object
                matched_url = api_match.get("api_url")
                for exchange in real_api_calls:
                    if exchange.request.url == matched_url:
                        api_match["exchange"] = exchange
                        break
            
            return api_match
            
        except Exception as e:
            logger.error(f"Phase 2 API matching failed: {e}")
            return None
    
    def _prepare_api_data_for_matching(self, exchanges: list[NetworkExchange]) -> list[dict[str, Any]]:
        """Prepare API data for Phase 2 matching - with actual data samples."""
        api_data = []
        
        for exchange in exchanges[:20]:  # Limit to top 20 APIs to avoid context overflow
            if exchange.response and exchange.response.body:
                # Parse and extract actual data samples
                try:
                    import json
                    
                    # Try to parse as JSON
                    if isinstance(exchange.response.body, str):
                        parsed_data = json.loads(exchange.response.body)
                    else:
                        parsed_data = exchange.response.body
                    
                    # Extract first few actual data items
                    data_sample = self._extract_data_samples(parsed_data)
                    
                    api_data.append({
                        "url": exchange.request.url,
                        "method": exchange.request.method,
                        "status": exchange.response.status_code,
                        "actual_data_sample": data_sample,  # Show actual data, not just structure
                        "full_response_preview": str(exchange.response.body)[:500] + "..." if len(str(exchange.response.body)) > 500 else str(exchange.response.body),
                    })
                    
                except (json.JSONDecodeError, Exception) as e:
                    # If not JSON or parsing fails, include raw sample
                    body = exchange.response.body
                    if len(body) > 1000:
                        body = body[:1000] + "...[truncated]"
                    
                    api_data.append({
                        "url": exchange.request.url,
                        "method": exchange.request.method,
                        "status": exchange.response.status_code,
                        "response_sample": body,
                        "parse_error": str(e)[:100],
                    })
        
        logger.debug(f"Prepared {len(api_data)} API responses with actual data samples")
        return api_data
    
    def _extract_data_samples(self, data: Any, max_items: int = 3) -> dict[str, Any]:
        """Extract actual data samples from API response."""
        samples = {}
        
        if isinstance(data, list) and len(data) > 0:
            # It's an array - show first few items
            samples["array_items"] = data[:min(max_items, len(data))]
            samples["total_count"] = len(data)
            
        elif isinstance(data, dict):
            # It's an object - look for arrays or interesting fields
            for key, value in data.items():
                if isinstance(value, list) and len(value) > 0:
                    # Found an array field - extract samples
                    samples[f"{key}_samples"] = value[:min(max_items, len(value))]
                    samples[f"{key}_count"] = len(value)
                elif isinstance(value, (str, int, float, bool)) and key not in ["id", "uuid", "timestamp"]:
                    # Include scalar values that might be relevant
                    samples[key] = value
                elif isinstance(value, dict) and len(samples) < 5:
                    # Nested object - recurse but limit depth
                    nested = self._extract_data_samples(value, max_items=2)
                    if nested:
                        samples[f"{key}_nested"] = nested
        
        return samples if samples else {"raw_preview": str(data)[:200]}
    
    def _create_extraction_plan(
        self,
        html_data: dict[str, Any],
        api_match: dict[str, Any] | None,
        page_data: PageData,
        user_intent: str,
    ) -> DataExtractionPlan:
        """Create extraction plan based on Phase 1 and Phase 2 results."""
        
        # If we found a matching API, use API proxy method
        if api_match and api_match.get("match_found"):
            logger.info(f"Using API proxy for: {api_match.get('api_url')}")
            
            from src.core.models import APITemplate
            
            exchange = api_match.get("exchange")
            if exchange:
                api_template = APITemplate(
                    endpoint_pattern=exchange.request.url,
                    method=exchange.request.method,
                    headers=exchange.request.headers,
                    query_params={},
                    body_template=exchange.request.body,
                )
            else:
                api_template = None
            
            return DataExtractionPlan(
                method=ExtractionMethod.API_PROXY,
                confidence_score=api_match.get("confidence", 0.8),
                api_template=api_template,
                data_structure=api_match.get("data_mapping", {}),
                explanation=f"Found matching API that returns the requested data: {api_match.get('reason', 'Data matches')}",
            )
        
        # Otherwise, use HTML scraping
        logger.info("No matching API found, using HTML scraping")
        
        # Create selectors based on HTML data found
        selectors = self._create_selectors_from_html_data(html_data)
        
        return DataExtractionPlan(
            method=ExtractionMethod.HTML_SCRAPE,
            confidence_score=html_data.get("confidence", 0.7),
            scraper_template=ScraperTemplate(selectors=selectors),
            data_structure=html_data.get("data_structure", {}),
            explanation=f"Data found in HTML: {html_data.get('summary', 'Will scrape from page')}",
        )
    
    def _create_selectors_from_html_data(self, html_data: dict[str, Any]) -> list[DataSelector]:
        """Create CSS selectors from HTML data analysis."""
        selectors = []
        
        # Get selectors from HTML analysis if available
        if html_data.get("selectors"):
            for selector_info in html_data["selectors"]:
                selectors.append(
                    DataSelector(
                        selector=selector_info.get("selector", "body"),
                        selector_type="css",
                        multiple=selector_info.get("multiple", False),
                        attribute=selector_info.get("attribute"),
                    )
                )
        
        # Add fallback selectors if none found
        if not selectors:
            selectors = self._generate_fallback_selectors(html_data.get("summary", ""))
        
        return selectors

    def _find_best_api_exchange(self, exchanges: list[NetworkExchange]) -> NetworkExchange | None:
        api_exchanges = [ex for ex in exchanges if ex.is_api_call and ex.response]
        
        if not api_exchanges:
            return None
        
        return max(
            api_exchanges,
            key=lambda ex: (ex.data_confidence, ex.contains_data, ex.response.status_code == 200),
        )

    def _create_fallback_plan(self, page_data: PageData, user_intent: str) -> DataExtractionPlan:
        logger.info("Creating fallback extraction plan using heuristics")
        
        
        api_exchanges = [ex for ex in page_data.network_exchanges if ex.is_api_call]
        
        if api_exchanges:
            # Create a basic API template for the first API found
            first_api = api_exchanges[0]
            api_template = APITemplate(
                endpoint_pattern=first_api.request.url,
                method=first_api.request.method,
                headers=first_api.request.headers,
                query_params={},
                body_template=first_api.request.body,
            )
            method = ExtractionMethod.API_PROXY
            confidence = 0.4
        else:
            api_template = None
            method = ExtractionMethod.HTML_SCRAPE
            confidence = 0.3
        
        fallback_selectors = self._generate_fallback_selectors(user_intent)
        
        plan = DataExtractionPlan(
            method=method,
            confidence_score=confidence,
            api_template=api_template,
            scraper_template=ScraperTemplate(selectors=fallback_selectors),
            explanation="Fallback plan created using heuristic analysis",
            fallback_method=ExtractionMethod.HTML_SCRAPE if method == ExtractionMethod.API_PROXY else None,
        )
        
        logger.info(f"Created fallback plan: {method.value} (confidence: {confidence:.2f})")
        return plan

    def _generate_fallback_selectors(self, user_intent: str) -> list[DataSelector]:
        intent_lower = user_intent.lower()
        selectors = []
        
        # Enhanced selectors for modern sites
        common_selectors = [
            "h1, h2, h3, h4",
            ".title, .heading, .name",
            ".content, .description, .text",
            "main, article, section",
            "[data-testid], [data-test], [data-cy]",
            "[role='main'], [role='article']",
        ]
        
        # Cryptocurrency-specific selectors
        if any(word in intent_lower for word in ["crypto", "coin", "token", "bitcoin", "ethereum"]):
            selectors.extend([
                # Table-based layouts (common for crypto sites)
                "table tr td:nth-child(1), table tr td:nth-child(2)",  # First two columns (name, price)
                "table tbody tr",  # All table rows
                ".coin-name, .cryptocurrency-name, .token-name",
                ".coin-symbol, .cryptocurrency-symbol",
                ".coin-price, .cryptocurrency-price, .token-price",
                "[data-symbol], [data-coin]",
                ".market-cap, .marketcap",
                # Grid layouts
                ".crypto-item, .coin-item, .token-item",
                "[class*='coin-'], [class*='crypto-'], [class*='token-']",
            ])
        
        # Price-related selectors
        if any(word in intent_lower for word in ["price", "cost", "money", "dollar", "usd", "btc", "eth"]):
            selectors.extend([
                # General price selectors
                ".price, .cost, .amount, .value",
                "[class*='price'], [class*='cost'], [class*='amount']",
                "*[data-price], *[data-cost], *[data-amount]",
                # Currency-specific
                "[class*='usd'], [class*='dollar']",
                # Table columns that might contain prices
                "td:contains('$'), th:contains('$')",
                "span:contains('$'), div:contains('$')",
            ])
        
        # Title/name selectors
        if any(word in intent_lower for word in ["title", "name", "heading"]):
            selectors.extend([
                "h1, h2, h3, h4, h5",
                ".title, .heading, .name, .label",
                "[class*='title'], [class*='heading'], [class*='name']",
                "a[href*='/']+:contains(text)",  # Links with text (often titles)
            ])
        
        # List/table content
        if any(word in intent_lower for word in ["list", "top", "ranking", "table"]):
            selectors.extend([
                "table tbody tr td",  # Table cells
                "ul li, ol li",  # List items
                ".list-item, .row, .entry",
                "[class*='list-'], [class*='row-'], [class*='item-']",
            ])
        
        # Description/content selectors
        if any(word in intent_lower for word in ["description", "content", "text", "summary"]):
            selectors.extend([
                ".content, .description, .summary",
                "p, .text, .paragraph",
                "[class*='description'], [class*='content'], [class*='text']",
                ".excerpt, .snippet",
            ])
        
        selectors.extend(common_selectors)
        
        unique_selectors = list(dict.fromkeys(selectors))[:10]
        
        return [
            DataSelector(
                selector=sel,
                selector_type="css",
                multiple=False,
            )
            for sel in unique_selectors
        ]

    async def test_extraction_plan(
        self,
        plan: DataExtractionPlan,
        page_data: PageData,
    ) -> dict[str, Any]:
        logger.info("Testing extraction plan")
        
        results = {
            "success": False,
            "data_extracted": {},
            "errors": [],
            "performance": {},
        }
        
        try:
            if plan.method in [ExtractionMethod.HTML_SCRAPE, ExtractionMethod.HYBRID]:
                if plan.scraper_template:
                    from src.browser.html_extractor import HTMLExtractor
                    
                    extractor = HTMLExtractor(page_data.html_content)
                    
                    for selector in plan.scraper_template.selectors[:3]:  # Test first 3 selectors
                        try:
                            data = extractor.extract_from_soup(selector)
                            if data:
                                results["data_extracted"][f"selector_{len(results['data_extracted'])}"] = str(data)[:200]
                        except Exception as e:
                            results["errors"].append(f"Selector failed: {str(e)}")
            
            results["success"] = len(results["data_extracted"]) > 0
            
        except Exception as e:
            results["errors"].append(f"Test failed: {str(e)}")
        
        logger.info(f"Test complete - Success: {results['success']}, Data points: {len(results['data_extracted'])}")
        return results

    def get_analysis_stats(self) -> dict[str, Any]:
        return {
            "gemini_model": self.gemini_client.get_model_info(),
            "fallback_enabled": self.fallback_enabled,
            "confidence_threshold": self.data_matcher.confidence_threshold,
        }