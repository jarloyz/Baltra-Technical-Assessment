import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    DATABASE_URL: str = "postgresql+psycopg2://user:password@db:5432/whatsapp_scheduler_db"
    WHATSAPP_CLOUD_API_URL: str = "https://graph.facebook.com/v22.0"
    WHATSAPP_PHONE_NUMBER_ID: str
    WHATSAPP_ACCESS_TOKEN: str
    WA_VERIFY_TOKEN: str = "mysecrettoken" # Default for webhook verification

    # Messaging defaults
    WHATSAPP_DEFAULT_TYPE: str = "text"  # "text" or "template"
    WHATSAPP_TEMPLATE_NAME: str | None = None  # e.g., "hello_world"
    WHATSAPP_TEMPLATE_LANGUAGE: str = "en_US"

settings = Settings()
