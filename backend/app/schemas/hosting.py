"""Contrats publics : aucun token ni texte chiffré dans les réponses."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.models.domain import DomainStatus
from app.models.hosting_account import HostingAccountStatus, HostingProvider


class HostingAccountCreate(BaseModel):
    provider: HostingProvider
    label: str | None = Field(default=None, max_length=255)
    api_token: SecretStr = Field(min_length=1, max_length=512)

    @field_validator("api_token")
    @classmethod
    def valid_token(cls, value: SecretStr) -> SecretStr:
        # Les tokens API sont ASCII ; exclure espaces et contrôles des headers HTTP.
        token = value.get_secret_value()
        if not token.isascii() or any(char.isspace() or ord(char) < 33 for char in token):
            raise ValueError("Token API invalide.")
        return value


class HostingAccountUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=255)
    api_token: SecretStr = Field(min_length=1, max_length=512)

    @field_validator("api_token")
    @classmethod
    def valid_token(cls, value: SecretStr) -> SecretStr:
        return HostingAccountCreate.valid_token(value)


class HostingAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    provider: HostingProvider
    label: str | None
    status: HostingAccountStatus
    last_checked_at: datetime | None
    created_at: datetime
    domains_count: int
    sync_error: str | None = None


class DomainRead(BaseModel):
    id: int
    client_id: int
    hosting_account_id: int
    provider: HostingProvider
    name: str
    expiration_date: date | None
    status: DomainStatus
    last_synced_at: datetime | None
