from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./tradingbot.db"
    jwt_secret_key: str = "dev-only-change-this-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    auth_cookie_name: str = "access_token"
    auth_cookie_secure: bool = False
    encryption_key: str = "ZEeQ8rElYy1sXP38gZE9metGu1NpWW8ZaaWY5ucb2Es="
    market_data_provider: str = Field(
        default="zerodha",
        validation_alias=AliasChoices("TRADINGBOT_MARKET_DATA_PROVIDER", "MARKET_DATA_PROVIDER"),
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="TRADINGBOT_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

