from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mongodb_uri: str = "mongodb://127.0.0.1:27017/bsquare_mobile"
    jwt_secret: str
    jwt_refresh_secret: str
    jwt_expires_in: str = "24h"
    jwt_refresh_expires_in: str = "7d"
    port: int = 5001
    node_env: str = "development"
    client_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://localhost:8080"
    upload_dir: str = "uploads"
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    linkedin_redirect_uri: str = ""
    linkedin_app_redirect_scheme: str = "bsquare"
    linkedin_web_redirect_uri: str = ""
    bsquare_admin_emails: str = ""
    resend_api_key: str = ""
    resend_from_email: str = "B Square <onboarding@resend.dev>"
    # Gmail etc. may apply; every application is still reviewed by a person.
    allow_personal_email_applications: bool = True
    # Google Events search for the Events tab (https://serpapi.com). Optional.
    serpapi_api_key: str = ""
    events_refresh_hours: int = 48
    events_daily_search_limit: int = 30
    # Only needed if "enhanced push security" is turned on in the Expo account.
    expo_access_token: str = ""
    apple_bundle_id: str = "com.cucuadvertising.bsquare"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
