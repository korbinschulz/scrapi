from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Google Gemini API
    gemini_api_key: str = Field(default="", env="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-1.5-flash", env="GEMINI_MODEL")
    gemini_temperature: float = Field(default=0.3, env="GEMINI_TEMPERATURE")
    gemini_max_tokens: int = Field(default=8192, env="GEMINI_MAX_TOKENS")

    # Redis Configuration
    redis_url: str | None = Field(default=None, env="REDIS_URL")
    redis_ttl_default: int = Field(default=600, env="REDIS_TTL_DEFAULT")
    redis_max_connections: int = Field(default=50, env="REDIS_MAX_CONNECTIONS")

    # Browser Configuration
    browser_headless: bool = Field(default=True, env="BROWSER_HEADLESS")
    browser_timeout: int = Field(default=90000, env="BROWSER_TIMEOUT")
    browser_pool_size: int = Field(default=5, env="BROWSER_POOL_SIZE")
    browser_user_agent: str | None = Field(
        default=None, env="BROWSER_USER_AGENT")
    browser_viewport_width: int = Field(
        default=1920, env="BROWSER_VIEWPORT_WIDTH")
    browser_viewport_height: int = Field(
        default=1080, env="BROWSER_VIEWPORT_HEIGHT")

    # Server Configuration
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    reload: bool = Field(default=False, env="RELOAD")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    workers: int = Field(default=1, env="WORKERS")

    # API Generation
    api_base_url: str = Field(
        default="http://localhost:8000", env="API_BASE_URL")
    max_concurrent_apis: int = Field(default=100, env="MAX_CONCURRENT_APIS")
    default_cache_ttl: int = Field(default=300, env="DEFAULT_CACHE_TTL")
    api_key_length: int = Field(default=32, env="API_KEY_LENGTH")

    # Security
    rate_limit_requests: int = Field(default=100, env="RATE_LIMIT_REQUESTS")
    rate_limit_period: int = Field(default=3600, env="RATE_LIMIT_PERIOD")
    cors_origins: list[str] = Field(default=["*"], env="CORS_ORIGINS")
    cors_credentials: bool = Field(default=True, env="CORS_CREDENTIALS")
    cors_methods: list[str] = Field(default=["*"], env="CORS_METHODS")
    cors_headers: list[str] = Field(default=["*"], env="CORS_HEADERS")

    # Monitoring
    enable_metrics: bool = Field(default=True, env="ENABLE_METRICS")
    metrics_port: int = Field(default=9090, env="METRICS_PORT")
    enable_tracing: bool = Field(default=False, env="ENABLE_TRACING")
    tracing_endpoint: str | None = Field(default=None, env="TRACING_ENDPOINT")

    # Limits
    max_page_size_mb: int = Field(default=50, env="MAX_PAGE_SIZE_MB")
    max_network_captures: int = Field(default=1000, env="MAX_NETWORK_CAPTURES")
    max_html_length: int = Field(default=10_000_000, env="MAX_HTML_LENGTH")
    max_response_size_mb: int = Field(default=10, env="MAX_RESPONSE_SIZE_MB")

    # Retry Configuration
    max_retries: int = Field(default=3, env="MAX_RETRIES")
    retry_delay: float = Field(default=1.0, env="RETRY_DELAY")
    retry_max_delay: float = Field(default=60.0, env="RETRY_MAX_DELAY")
    retry_multiplier: float = Field(default=2.0, env="RETRY_MULTIPLIER")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v = v.upper()
        if v not in valid_levels:
            raise ValueError(f"log_level must be one of {valid_levels}")
        return v

    @field_validator("gemini_temperature")
    @classmethod
    def validate_temperature(cls, v: float) -> float:
        if not 0 <= v <= 2:
            raise ValueError("gemini_temperature must be between 0 and 2")
        return v

    @field_validator("cors_origins")
    @classmethod
    def parse_cors_origins(cls, v: list[str] | str) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @property
    def is_production(self) -> bool:
        return self.log_level != "DEBUG" and not self.reload

    @property
    def redis_enabled(self) -> bool:
        return self.redis_url is not None

    @property
    def tracing_enabled(self) -> bool:
        return self.enable_tracing and self.tracing_endpoint is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
