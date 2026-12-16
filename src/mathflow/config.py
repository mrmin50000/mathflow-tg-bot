from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = Field(default="")
    database_url: str = "postgresql+asyncpg://mathflow:mathflow@localhost:5432/mathflow"
    tz: str = "Europe/Moscow"
    log_level: str = "INFO"

    morning_hour: int = 9
    morning_minute: int = 0
    evening_hour: int = 20
    evening_minute: int = 0
    weekly_review_weekday: str = "sun"  # APScheduler cron day_of_week
    weekly_review_hour: int = 12
    weekly_review_minute: int = 0


settings = Settings()
