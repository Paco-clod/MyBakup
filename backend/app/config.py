"""Configuration typée chargée depuis les variables d'environnement."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration locale de l'application, sans clé versionnée par défaut."""

    app_name: str = "MyBakup Backend"
    app_version: str = "0.1.0"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    intake_provider: Literal["mistral", "mock"] = "mistral"
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"
    mistral_base_url: str = "https://api.mistral.ai/v1"
    mistral_timeout_seconds: float = 8.0
    sla_escalation_phone_primary: str = "+33605837368"
    sla_escalation_phone_secondary: str = "+33605514194"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
