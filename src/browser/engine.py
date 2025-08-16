import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from src.core.config import get_settings
from src.core.exceptions import BrowserError, PageLoadError
from src.core.models import BrowserConfig, PageData

logger = logging.getLogger(__name__)


class BrowserEngine:
    def __init__(self, config: BrowserConfig | None = None):
        self.config = config or self._get_default_config()
        self.playwright: Playwright | None = None
        self.browser: Browser | None = None
        self.context: BrowserContext | None = None
        self._is_initialized = False

    def _get_default_config(self) -> BrowserConfig:
        settings = get_settings()
        return BrowserConfig(
            headless=settings.browser_headless,
            timeout=settings.browser_timeout,
            user_agent=settings.browser_user_agent,
        )

    async def initialize(self) -> None:
        if self._is_initialized:
            return

        try:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=self.config.headless,
                args=self.config.args or [
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--disable-web-security",
                    "--no-sandbox",
                    "--disable-http2",  # Fix HTTP2 protocol errors
                    "--ignore-certificate-errors",
                    "--disable-features=IsolateOrigins,site-per-process",
                ],
                handle_sigint=self.config.handle_sigint,
                handle_sigterm=self.config.handle_sigterm,
                handle_sighup=self.config.handle_sighup,
            )
            self._is_initialized = True
            logger.info("Browser engine initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize browser: {e}")
            raise BrowserError(f"Browser initialization failed: {str(e)}")

    async def close(self) -> None:
        if self.context:
            await self.context.close()
            self.context = None

        if self.browser:
            await self.browser.close()
            self.browser = None

        if self.playwright:
            await self.playwright.stop()
            self.playwright = None

        self._is_initialized = False
        logger.info("Browser engine closed")

    @asynccontextmanager
    async def create_context(self) -> AsyncGenerator[BrowserContext, None]:
        if not self._is_initialized:
            await self.initialize()

        try:
            context = await self.browser.new_context(
                viewport={
                    "width": self.config.viewport.width,
                    "height": self.config.viewport.height,
                },
                user_agent=self.config.user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                ignore_https_errors=True,  # Always ignore HTTPS errors
                bypass_csp=True,  # Bypass Content Security Policy
            )
            yield context
        finally:
            await context.close()

    async def load_page(
        self,
        url: str,
        wait_for: str = "networkidle",
        timeout: int | None = None,
    ) -> Page:
        if not self._is_initialized:
            await self.initialize()

        timeout = timeout or self.config.timeout

        async with self.create_context() as context:
            page = await context.new_page()

            try:
                await page.goto(
                    url,
                    wait_until=wait_for,
                    timeout=timeout,
                )
                return page
            except Exception as e:
                logger.error(f"Failed to load page {url}: {e}")
                raise PageLoadError(
                    f"Failed to load page: {str(e)}",
                    url=url,
                    timeout=timeout,
                )

    async def load_and_capture(
        self,
        url: str,
        capture_network: bool = True,
        capture_screenshot: bool = False,
        wait_for_selector: str | None = None,
    ) -> PageData:
        start_time = datetime.now()

        async with self.create_context() as context:
            page = await context.new_page()

            network_exchanges = []
            if capture_network:
                from .network_monitor import NetworkMonitor

                monitor = NetworkMonitor()
                network_exchanges = await monitor.setup_interceptors(page)

            try:
                # Use a more lenient wait strategy for problematic sites
                timeout_ms = self.config.timeout or 90000
                logger.info(f"Loading page with timeout: {timeout_ms}ms")
                
                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",  # Changed from networkidle to be less strict
                    timeout=timeout_ms,
                )

                if wait_for_selector:
                    await page.wait_for_selector(
                        wait_for_selector,
                        timeout=self.config.timeout,
                    )

                # Try to wait for network idle but don't fail if it times out
                try:
                    await page.wait_for_load_state(
                        "networkidle", 
                        timeout=5000  # Only wait 5 seconds for network idle
                    )
                except Exception as e:
                    logger.warning(f"Network idle timeout (continuing anyway): {e}")

                html_content = await page.content()
                final_url = page.url

                cookies = await context.cookies()
                cookie_dict = {c["name"]: c["value"] for c in cookies}

                local_storage = await page.evaluate("() => Object.entries(localStorage)")
                local_storage_dict = dict(local_storage) if local_storage else {}

                session_storage = await page.evaluate("() => Object.entries(sessionStorage)")
                session_storage_dict = dict(session_storage) if session_storage else {}

                screenshot = None
                if capture_screenshot:
                    screenshot = await page.screenshot(full_page=True)

                load_time_ms = int((datetime.now() - start_time).total_seconds() * 1000)

                return PageData(
                    url=url,
                    final_url=final_url,
                    html_content=html_content,
                    network_exchanges=network_exchanges,
                    cookies=cookie_dict,
                    local_storage=local_storage_dict,
                    session_storage=session_storage_dict,
                    rendered_at=datetime.now(),
                    load_time_ms=load_time_ms,
                    javascript_enabled=True,
                    screenshot=screenshot,
                )

            except Exception as e:
                logger.error(f"Error capturing page data for {url}: {e}")
                raise BrowserError(f"Failed to capture page data: {str(e)}")


class BrowserPool:
    def __init__(self, size: int = 5):
        self.size = size
        self.pool: asyncio.Queue[BrowserEngine] = asyncio.Queue(maxsize=size)
        self._lock = asyncio.Lock()
        self._created_count = 0

    async def _create_browser(self) -> BrowserEngine:
        browser = BrowserEngine()
        await browser.initialize()
        return browser

    async def acquire(self) -> BrowserEngine:
        try:
            browser = self.pool.get_nowait()
            logger.debug("Acquired browser from pool")
            return browser
        except asyncio.QueueEmpty:
            async with self._lock:
                if self._created_count < self.size:
                    browser = await self._create_browser()
                    self._created_count += 1
                    logger.info(f"Created new browser (total: {self._created_count})")
                    return browser

            browser = await self.pool.get()
            logger.debug("Acquired browser from pool after waiting")
            return browser

    async def release(self, browser: BrowserEngine) -> None:
        try:
            await self.pool.put(browser)
            logger.debug("Released browser back to pool")
        except asyncio.QueueFull:
            await browser.close()
            logger.warning("Pool full, closed browser instead of returning")

    async def close_all(self) -> None:
        browsers_closed = 0
        while not self.pool.empty():
            try:
                browser = self.pool.get_nowait()
                await browser.close()
                browsers_closed += 1
            except asyncio.QueueEmpty:
                break

        logger.info(f"Closed {browsers_closed} browsers from pool")
        self._created_count = 0

    @asynccontextmanager
    async def get_browser(self) -> AsyncGenerator[BrowserEngine, None]:
        browser = await self.acquire()
        try:
            yield browser
        finally:
            await self.release(browser)
