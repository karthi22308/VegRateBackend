from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_secret_key: str = "change-this-in-production"
    frontend_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    database_url: str
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_mode: str = "test"

    @property
    def allowed_origins(self) -> list[str]:
        if self.app_env == "production":
            return [self.frontend_url]
        return [self.frontend_url, "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
