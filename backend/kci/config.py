"""Runtime configuration, read from environment variables (never hard-code secrets)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://kci:kci@localhost:5432/kci"
    # Free personal key from https://data.gov.in (My Account -> API key).
    data_gov_in_api_key: str = ""
    # Public demo key published by data.gov.in. Returns at most 10 rows per call.
    data_gov_in_demo_key: str = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"
    http_timeout_seconds: float = 60.0
    # Comma separated list of allowed frontend origins for CORS.
    cors_origins: str = "*"

    @property
    def effective_data_gov_key(self) -> str:
        return self.data_gov_in_api_key or self.data_gov_in_demo_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
