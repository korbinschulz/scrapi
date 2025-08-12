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
        logger.info(f"Starting intelligent analysis for: {page_data.url}")
        
        try:
            network_data = self._prepare_network_data(page_data.network_exchanges)
            
            gemini_response = await self.gemini_client.analyze_page_content(
                html_content=page_data.html_content,
                network_data=network_data,
                user_intent=user_intent,
                url=page_data.url,
            )
            
            plan = self.data_matcher.process_gemini_analysis(
                gemini_response=gemini_response,
                network_exchanges=page_data.network_exchanges,
                user_intent=user_intent,
            )
            
            plan = await self._enhance_plan_with_detailed_analysis(plan, page_data, user_intent)
            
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

    def _prepare_network_data(self, exchanges: list[NetworkExchange]) -> list[dict[str, Any]]:
        network_data = []
        
        for exchange in exchanges:
            if exchange.is_api_call:
                data = {
                    "request": {
                        "url": exchange.request.url,
                        "method": exchange.request.method,
                        "headers": exchange.request.headers,
                    },
                    "is_api_call": exchange.is_api_call,
                    "contains_data": exchange.contains_data,
                    "data_confidence": exchange.data_confidence,
                }
                
                if exchange.response:
                    data["response"] = {
                        "status_code": exchange.response.status_code,
                        "headers": exchange.response.headers,
                        "body": exchange.response.body[:1000],  # Limit size for prompt
                    }
                
                network_data.append(data)
        
        return network_data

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
            method = ExtractionMethod.API_PROXY
            confidence = 0.4
        else:
            method = ExtractionMethod.HTML_SCRAPE
            confidence = 0.3
        
        fallback_selectors = self._generate_fallback_selectors(user_intent)
        
        plan = DataExtractionPlan(
            method=method,
            confidence_score=confidence,
            scraper_template=ScraperTemplate(selectors=fallback_selectors),
            explanation="Fallback plan created using heuristic analysis",
            fallback_method=ExtractionMethod.HTML_SCRAPE if method == ExtractionMethod.API_PROXY else None,
        )
        
        logger.info(f"Created fallback plan: {method.value} (confidence: {confidence:.2f})")
        return plan

    def _generate_fallback_selectors(self, user_intent: str) -> list[DataSelector]:
        intent_lower = user_intent.lower()
        selectors = []
        
        common_selectors = [
            "h1, h2, h3",
            ".title, .heading",
            ".content, .description",
            ".price, .cost, .amount",
            ".name, .title",
            "[data-testid*='content']",
            "main, article, section",
        ]
        
        if any(word in intent_lower for word in ["price", "cost", "money", "dollar"]):
            selectors.extend([
                ".price, .cost, .amount",
                "[class*='price'], [class*='cost']",
                "*[data-price], *[data-cost]",
            ])
        
        if any(word in intent_lower for word in ["title", "name", "heading"]):
            selectors.extend([
                "h1, h2, h3",
                ".title, .heading, .name",
                "[class*='title'], [class*='heading']",
            ])
        
        if any(word in intent_lower for word in ["description", "content", "text"]):
            selectors.extend([
                ".content, .description",
                "p, .text",
                "[class*='description'], [class*='content']",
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