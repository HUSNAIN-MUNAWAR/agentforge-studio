from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AgentForge Studio"
    app_mode: str = "local"
    database_url: str = "sqlite:///./agentforge.db"
    redis_url: str = "redis://localhost:6379/0"
    queue_name: str = "agentforge-runs"
    queue_execution_mode: str = "redis"  # redis | sync; tests may use sync
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    llm_provider: Literal["mock", "ollama", "openai_compatible"] = "openai_compatible"
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_max_tokens: int = Field(default=1200, ge=1, le=32768)
    max_steps_per_run: int = Field(default=32, ge=1, le=1000)
    max_cost_per_run_usd: float = Field(default=1.0, ge=0, le=100000)
    web_search_endpoint: str = ""
    max_upload_mb: int = Field(default=10, ge=1, le=1024)
    cors_origins: str = "http://localhost:3000"
    jwt_secret: str = "change-me-for-local-dev"
    metrics_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
