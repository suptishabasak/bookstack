from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(60, gt=0)
    loan_days: int = Field(14, gt=0)
    max_active_loans: int = Field(3, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
