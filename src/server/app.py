import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.browser import BrowserPool
from src.core.config import get_settings
from src.core.exceptions import ScrapiError
from src.server.middleware import LoggingMiddleware, RateLimitMiddleware
from src.server.routes import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

browser_pool: BrowserPool | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    global browser_pool

    settings = get_settings()
    logger.info("Starting Scrapi server...")

    browser_pool = BrowserPool(size=settings.browser_pool_size)
    app.state.browser_pool = browser_pool
    app.state.settings = settings

    logger.info(f"Browser pool initialized with size: {settings.browser_pool_size}")

    yield

    logger.info("Shutting down Scrapi server...")
    if browser_pool:
        await browser_pool.close_all()
    logger.info("Server shutdown complete")


app = FastAPI(
    title="Scrapi",
    description="Intelligent API generation from web pages",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_credentials,
    allow_methods=settings.cors_methods,
    allow_headers=settings.cors_headers,
)

app.add_middleware(LoggingMiddleware)
app.add_middleware(RateLimitMiddleware)

app.include_router(router)

# Mount static files for frontend
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.exception_handler(ScrapiError)
async def scrapi_exception_handler(request, exc: ScrapiError):
    return JSONResponse(
        status_code=400,
        content=exc.to_dict(),
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "INTERNAL_ERROR",
            "message": "An internal error occurred",
            "details": {"error": str(exc) if not settings.is_production else "Internal server error"},
        },
    )


@app.get("/")
async def root():
    from fastapi.responses import FileResponse
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "browser_pool_size": settings.browser_pool_size,
        "redis_enabled": settings.redis_enabled,
    }


def main():
    settings = get_settings()
    uvicorn.run(
        "src.server.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.reload,
        log_level=settings.log_level.lower(),
        workers=settings.workers if not settings.reload else 1,
    )


if __name__ == "__main__":
    main()
