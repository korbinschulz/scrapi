from typing import Any


class ScrapiError(Exception):
    """Base exception for all Scrapi errors"""

    def __init__(
        self,
        message: str,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        self.message = message
        self.error_code = error_code or self.__class__.__name__
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.error_code,
            "message": self.message,
            "details": self.details,
        }


class BrowserError(ScrapiError):
    """Raised when browser automation fails"""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "BROWSER_ERROR", details)


class NetworkError(BrowserError):
    """Raised when network capture fails"""

    def __init__(self, message: str, url: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["url"] = url
        super().__init__(message, details)


class PageLoadError(BrowserError):
    """Raised when page fails to load"""

    def __init__(self, message: str, url: str, timeout: int, details: dict[str, Any] | None = None):
        details = details or {}
        details.update({"url": url, "timeout": timeout})
        super().__init__(message, details)


class AnalysisError(ScrapiError):
    """Raised when AI analysis fails"""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "ANALYSIS_ERROR", details)


class GeminiError(AnalysisError):
    """Raised when Gemini API fails"""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, details)
        self.error_code = "GEMINI_ERROR"


class DataMatchingError(AnalysisError):
    """Raised when data matching fails"""

    def __init__(self, message: str, intent: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["intent"] = intent
        super().__init__(message, details)
        self.error_code = "DATA_MATCHING_ERROR"


class GenerationError(ScrapiError):
    """Raised when API generation fails"""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, "GENERATION_ERROR", details)


class TemplateError(GenerationError):
    """Raised when template processing fails"""

    def __init__(self, message: str, template_type: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["template_type"] = template_type
        super().__init__(message, details)
        self.error_code = "TEMPLATE_ERROR"


class ValidationError(ScrapiError):
    """Raised when input validation fails"""

    def __init__(self, message: str, field: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["field"] = field
        super().__init__(message, "VALIDATION_ERROR", details)


class RateLimitError(ScrapiError):
    """Raised when rate limit is exceeded"""

    def __init__(self, message: str, limit: int, reset_time: int, details: dict[str, Any] | None = None):
        details = details or {}
        details.update({"limit": limit, "reset_time": reset_time})
        super().__init__(message, "RATE_LIMIT_ERROR", details)


class CacheError(ScrapiError):
    """Raised when cache operations fail"""

    def __init__(self, message: str, operation: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["operation"] = operation
        super().__init__(message, "CACHE_ERROR", details)


class AuthenticationError(ScrapiError):
    """Raised when authentication fails"""

    def __init__(self, message: str, auth_type: str, details: dict[str, Any] | None = None):
        details = details or {}
        details["auth_type"] = auth_type
        super().__init__(message, "AUTH_ERROR", details)


class TimeoutError(ScrapiError):
    """Raised when operation times out"""

    def __init__(self, message: str, timeout: int, operation: str, details: dict[str, Any] | None = None):
        details = details or {}
        details.update({"timeout": timeout, "operation": operation})
        super().__init__(message, "TIMEOUT_ERROR", details)
