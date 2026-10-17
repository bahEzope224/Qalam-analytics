"""
Configuration centralisée via variables d'environnement.
Utilise pydantic-settings pour la validation et le chargement depuis .env.
"""

from typing import List, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Toutes les variables de configuration de l'application.
    Les valeurs peuvent être surchargées via le fichier .env ou l'environnement système.
    """

    # --- Identité de l'application ---
    APP_NAME: str = "Analytics Platform API"
    API_VERSION: str = "v1"
    ENV: Literal["development", "testing", "staging", "production"] = "development"

    # --- Sécurité ---
    SECRET_KEY: str = Field(..., repr=False)
    ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)
    AUTH_ENABLED: bool = True

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        if len(value.strip()) < 32 or value.lower().startswith(("changeme", "change-me", "replace-me")):
            raise ValueError("SECRET_KEY doit être une clé privée aléatoire d'au moins 32 caractères.")
        # Ne pas modifier la valeur : elle chiffre aussi les credentials existants.
        return value

    @field_validator("AUTH_ENABLED")
    @classmethod
    def require_authentication(cls, value: bool) -> bool:
        if not value:
            raise ValueError("AUTH_ENABLED doit être true ; l'accès anonyme n'est pas autorisé.")
        return value

    # --- Base de données ---
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/analytics_db"

    # --- Google Analytics 4 & OAuth Multi-Clients ---
    GA4_CREDENTIALS_PATH: str = "credentials/ga4_service_account.json"
    GA4_DEFAULT_PROPERTY_ID: str = ""  # ex: "properties/123456789"
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_STATE_TTL_SECONDS: int = Field(default=600, gt=0, le=900)
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:8000/api/v1/clients/google/callback"
    GOOGLE_OAUTH_SCOPES: List[str] = [
        "https://www.googleapis.com/auth/analytics.readonly",
        "https://www.googleapis.com/auth/userinfo.email",
        "openid",
    ]

    # --- CORS / Hôtes ---
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    ALLOWED_HOSTS: List[str] = ["*"]

    # --- Redis (optionnel – cache / Celery broker) ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_TIMEZONE: str = "Europe/Paris"

    # --- Rétention des données ---
    SNAPSHOT_RETENTION_DAYS: int = 365  # jours de conservation des snapshots GA4

    @model_validator(mode="after")
    def require_safe_production_configuration(self) -> "Settings":
        if self.ENV == "production":
            if not self.ALLOWED_HOSTS or any(
                not host.strip() or "*" in host or "/" in host or ":" in host
                for host in self.ALLOWED_HOSTS
            ):
                raise ValueError("En production, ALLOWED_HOSTS doit contenir des hôtes explicites sans wildcard.")
            for origin in self.ALLOWED_ORIGINS:
                parsed = urlsplit(origin)
                if (parsed.scheme != "https" or not parsed.hostname or "*" in origin
                        or parsed.username or parsed.password or parsed.query
                        or parsed.fragment or parsed.path):
                    raise ValueError("En production, ALLOWED_ORIGINS doit contenir des origines HTTPS explicites.")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        hide_input_in_errors=True,
    )


# Instance globale importée partout dans l'application
settings = Settings()
