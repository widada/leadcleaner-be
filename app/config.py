"""
LeadCleaner AI - Configuration
Pydantic Settings for environment-based configuration.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "LeadCleaner"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = True

    # API Server
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # MongoDB
    mongo_uri: str = "mongodb://admin:adminpassword@localhost:27017"
    mongo_db: str = "leadcleaner"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"

    # Storage
    storage_type: Literal["local", "s3"] = "local"
    upload_dir: str = "./uploads"
    export_dir: str = "./exports"
    max_upload_size_mb: int = 50

    # Processing
    batch_size: int = Field(default=300, ge=50, le=1000)
    web_fetch_timeout: int = Field(default=8, ge=1, le=30)
    web_max_pages: int = Field(default=4, ge=1, le=10)
    web_fetch_concurrency: int = Field(default=20, ge=1, le=100)
    worker_concurrency: int = Field(default=4, ge=1, le=20)
    batch_fail_threshold: float = Field(default=0.2, ge=0.0, le=1.0)

    # NeverBounce API
    neverbounce_api_key: str = ""

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_max_retries: int = Field(default=2, ge=0, le=5)

    # Web Snapshot Cache
    web_snapshot_ttl_days: int = Field(default=14, ge=1, le=90)

    # Scoring weights (must sum to 100)
    score_weight_deliverability: int = Field(default=40, ge=0, le=100)
    score_weight_decision_maker: int = Field(default=30, ge=0, le=100)
    score_weight_company_real: int = Field(default=20, ge=0, le=100)
    score_weight_enrichment: int = Field(default=10, ge=0, le=100)

    # Scoring thresholds
    score_threshold_good: int = Field(default=75, ge=0, le=100)
    score_threshold_risky: int = Field(default=45, ge=0, le=100)

    # Penalties
    penalty_role_email: int = Field(default=20, ge=0, le=50)
    penalty_risk_flag: int = Field(default=10, ge=0, le=30)
    penalty_max_flags: int = Field(default=30, ge=0, le=100)

    # Auth
    api_key_header: str = "X-API-Key"

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.app_env == "development"

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()
