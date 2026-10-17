"""
Schémas Pydantic – Client.

Couvre les requêtes et réponses API pour la gestion des clients
de l'agence QALAM SOFTWARE (cahier des charges V4).
"""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field

from app.schemas.site import SiteSchema


# ---------------------------------------------------------------------------
# Schémas de base
# ---------------------------------------------------------------------------

class ClientBase(BaseModel):
    """Champs communs partagés entre création et mise à jour."""
    name: str = Field(..., min_length=1, max_length=255, examples=["Qalam Software Corp"])
    contact_email: EmailStr | None = Field(None, examples=["contact@qalam.ma"])


# ---------------------------------------------------------------------------
# Création & Mise à jour
# ---------------------------------------------------------------------------

class ClientCreate(ClientBase):
    """Payload pour créer un nouveau client."""
    pass


class ClientUpdate(BaseModel):
    """Payload pour modifier un client existant (mise à jour partielle)."""
    name: str | None = Field(None, min_length=1, max_length=255)
    contact_email: EmailStr | None = None


# ---------------------------------------------------------------------------
# Réponses API
# ---------------------------------------------------------------------------

class ClientSchema(ClientBase):
    """
    Représentation publique synthétique d'un client.
    Utilisée dans les listes et tableaux.
    """
    id: int
    created_at: datetime
    updated_at: datetime
    sites_count: int = Field(0, description="Nombre de sites appartenant à ce client.")

    model_config = {"from_attributes": True}


class ClientDetailSchema(ClientSchema):
    """
    Représentation détaillée d'un client.
    Inclut la liste complète de ses sites rattachés.
    """
    sites: list[SiteSchema] = Field(default_factory=list, description="Liste des sites du client.")

    model_config = {"from_attributes": True}


class GoogleAccountSchema(BaseModel):
    """
    Représentation publique d'un compte Google connecté pour un client.
    Les tokens chiffrés ne sont JAMAIS exposés dans l'API.
    """
    id: int
    client_id: int
    google_email: str
    is_active: bool
    connected_at: datetime
    last_refreshed_at: datetime | None = None
    token_expires_at: datetime | None = None
    last_error: str | None = None

    model_config = {"from_attributes": True}


class GoogleAuthUrlResponse(BaseModel):
    """Réponse contenant l'URL de consentement Google OAuth."""
    auth_url: str

