import logging
import time
from collections import defaultdict
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.config import get_settings
from src.core.exceptions import RateLimitError

logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.time()

        logger.info(f"Request: {request.method} {request.url.path}")

        response = await call_next(request)

        process_time = time.time() - start_time
        logger.info(
            f"Response: {request.method} {request.url.path} "
            f"- Status: {response.status_code} - Time: {process_time:.3f}s"
        )

        response.headers["X-Process-Time"] = str(process_time)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.settings = get_settings()
        self.request_counts = defaultdict(list)
        self.cleanup_interval = 60
        self.last_cleanup = time.time()

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.url.path in ["/health", "/", "/docs", "/openapi.json"]:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        api_key = request.headers.get("X-API-Key", client_ip)

        current_time = time.time()

        if current_time - self.last_cleanup > self.cleanup_interval:
            self._cleanup_old_requests()
            self.last_cleanup = current_time

        if not self._check_rate_limit(api_key, current_time):
            reset_time = int(current_time + self.settings.rate_limit_period)
            raise RateLimitError(
                "Rate limit exceeded",
                limit=self.settings.rate_limit_requests,
                reset_time=reset_time,
            )

        self.request_counts[api_key].append(current_time)

        response = await call_next(request)

        remaining = self._get_remaining_requests(api_key, current_time)
        response.headers["X-RateLimit-Limit"] = str(self.settings.rate_limit_requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(int(current_time + self.settings.rate_limit_period))

        return response

    def _check_rate_limit(self, key: str, current_time: float) -> bool:
        window_start = current_time - self.settings.rate_limit_period

        self.request_counts[key] = [
            t for t in self.request_counts[key] if t > window_start
        ]

        return len(self.request_counts[key]) < self.settings.rate_limit_requests

    def _get_remaining_requests(self, key: str, current_time: float) -> int:
        window_start = current_time - self.settings.rate_limit_period
        recent_requests = [
            t for t in self.request_counts[key] if t > window_start
        ]
        return max(0, self.settings.rate_limit_requests - len(recent_requests))

    def _cleanup_old_requests(self):
        current_time = time.time()
        window_start = current_time - self.settings.rate_limit_period

        for key in list(self.request_counts.keys()):
            self.request_counts[key] = [
                t for t in self.request_counts[key] if t > window_start
            ]
            if not self.request_counts[key]:
                del self.request_counts[key]
