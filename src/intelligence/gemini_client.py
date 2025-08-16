import json
import logging
from typing import Any

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from src.core.config import get_settings
from src.core.exceptions import GeminiError

logger = logging.getLogger(__name__)


class GeminiClient:
    def __init__(self):
        self.settings = get_settings()
        self._configure_client()
        self.model = None
        self._initialize_model()

    def _configure_client(self) -> None:
        if not self.settings.gemini_api_key:
            raise GeminiError("GEMINI_API_KEY not configured")
        
        genai.configure(api_key=self.settings.gemini_api_key)
        logger.info("Gemini API client configured")

    def _initialize_model(self) -> None:
        try:
            self.model = genai.GenerativeModel(
                model_name=self.settings.gemini_model,
                generation_config=genai.types.GenerationConfig(
                    temperature=self.settings.gemini_temperature,
                    max_output_tokens=self.settings.gemini_max_tokens,
                    response_mime_type="application/json",
                ),
            )
            logger.info(f"Initialized Gemini model: {self.settings.gemini_model}")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini model: {e}")
            raise GeminiError(f"Model initialization failed: {str(e)}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        reraise=True,
    )
    async def generate_response(self, prompt: str) -> dict[str, Any]:
        try:
            logger.debug(f"Sending prompt to Gemini (length: {len(prompt)} chars)")
            
            # Log first 500 chars of prompt for debugging
            logger.debug(f"Prompt preview: {prompt[:500]}...")
            
            response = self.model.generate_content(prompt)
            
            if not response.text:
                raise GeminiError("Empty response from Gemini")
            
            try:
                result = json.loads(response.text)
                logger.debug("Successfully parsed JSON response from Gemini")
                
                # Log key parts of response for debugging
                if 'data_found' in result:
                    logger.info(f"Gemini Phase 1 result: data_found={result.get('data_found')}, confidence={result.get('confidence', 'N/A')}")
                    if result.get('extracted_data'):
                        logger.debug(f"Extracted data sample: {str(result.get('extracted_data'))[:200]}")
                
                if 'match_found' in result:
                    api_url = result.get('api_url', 'None')
                    api_url_display = api_url[:100] if api_url else 'None'
                    reason = result.get('reason', 'No reason provided')
                    confidence = result.get('confidence', 0)
                    logger.info(f"Gemini Phase 2 result: match_found={result.get('match_found')}, API={api_url_display}")
                    logger.info(f"Gemini reasoning: {reason}")
                    logger.info(f"Gemini confidence: {confidence}")
                    
                    # Log the full response for debugging
                    logger.debug(f"Full Phase 2 response: {json.dumps(result, indent=2)}")
                
                return result
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse Gemini response as JSON: {e}")
                logger.debug(f"Raw response: {response.text[:500]}...")
                raise GeminiError(f"Invalid JSON response: {str(e)}")
                
        except Exception as e:
            if isinstance(e, GeminiError):
                raise
            logger.error(f"Gemini API error: {e}")
            raise GeminiError(f"API request failed: {str(e)}")

    async def find_data_in_html(
        self,
        html_content: str,
        user_intent: str,
        url: str,
    ) -> dict[str, Any]:
        """Phase 1: Find specific data in HTML matching user intent."""
        from .prompts import PromptTemplates
        
        prompt = PromptTemplates.create_phase1_html_analysis_prompt(
            html_content=html_content,
            user_intent=user_intent,
            url=url,
        )
        
        logger.info(f"Phase 1: Finding data in HTML for: '{user_intent}'")
        return await self.generate_response(prompt)
    
    async def match_data_to_apis(
        self,
        html_data: dict[str, Any],
        api_data: list[dict[str, Any]],
        user_intent: str,
    ) -> dict[str, Any]:
        """Phase 2: Match HTML data to API responses."""
        from .prompts import PromptTemplates
        
        prompt = PromptTemplates.create_phase2_api_matching_prompt(
            html_data=html_data,
            api_data=api_data,
            user_intent=user_intent,
        )
        
        logger.info(f"Phase 2: Matching data to {len(api_data)} API endpoints")
        return await self.generate_response(prompt)
    
    async def analyze_page_content(
        self,
        html_content: str,
        network_data: list[dict[str, Any]],
        user_intent: str,
        url: str,
    ) -> dict[str, Any]:
        """Legacy method for backward compatibility."""
        from .prompts import PromptTemplates
        
        prompt = PromptTemplates.create_analysis_prompt(
            html_content=html_content,
            network_data=network_data,
            user_intent=user_intent,
            url=url,
        )
        
        logger.info(f"Analyzing page content for intent: '{user_intent}'")
        return await self.generate_response(prompt)

    async def extract_data_selectors(
        self,
        html_content: str,
        data_description: str,
    ) -> dict[str, Any]:
        from .prompts import PromptTemplates
        
        prompt = PromptTemplates.create_selector_prompt(
            html_content=html_content,
            data_description=data_description,
        )
        
        logger.info(f"Extracting selectors for: '{data_description}'")
        return await self.generate_response(prompt)

    async def analyze_api_response(
        self,
        api_response: str,
        user_intent: str,
    ) -> dict[str, Any]:
        from .prompts import PromptTemplates
        
        prompt = PromptTemplates.create_api_analysis_prompt(
            api_response=api_response,
            user_intent=user_intent,
        )
        
        logger.info(f"Analyzing API response for intent: '{user_intent}'")
        return await self.generate_response(prompt)

    def get_model_info(self) -> dict[str, Any]:
        return {
            "model_name": self.settings.gemini_model,
            "temperature": self.settings.gemini_temperature,
            "max_tokens": self.settings.gemini_max_tokens,
            "configured": self.model is not None,
        }