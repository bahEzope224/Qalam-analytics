"""
Schémas Pydantic – Site.

Couvre les réponses API pour :
- screen_3 : liste "Sites Gérés" (tableau multi-sites)
- screen_4 : tableau de bord (cards par site)
- screen_2 : paramètres (CRUD des sites suivis)
"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.site import SiteStatus


# ---------------------------------------------------------------------------
# Schémas de base
# ---------------------------------------------------------------------------

class SiteBase(BaseModel):
    """Champs communs partagés entre création et mise à jour."""
    name: str = Field(..., min_length=1, max_length=255, examples=["Certiskool.fr"])
    url: str = Field(..., examples=["https://certiskool.fr"])
    ga4_property_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        examples=["258493021"],
        description="Identifiant numérique de la propriété GA4 (sans le préfixe 'properties/').",
    )


# ---------------------------------------------------------------------------
# Création / mise à jour
# ---------------------------------------------------------------------------

class SiteCreate(SiteBase):
  
    client_id: int | None = Field(
        None, description="ID du client propriétaire auquel rattacher le site (optionnel)."
    )



    google_account_id: int | None = Field(
        None, description="Compte Google du client à utiliser pour ce site."
    )


class SiteUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    url: str | None = None
    ga4_property_id: str | None = None
    is_active: bool | None = None
    client_id: int | None = None
    google_account_id: int | None = Field(
        None, description="Compte Google choisi (null pour retirer le choix)."
    )


# ---------------------------------------------------------------------------
# Reponses API
# ---------------------------------------------------------------------------

class SiteSchema(BaseModel):
    
    id: int
    name: str
    url: str
    ga4_property_id: str
    status: SiteStatus
    health_score: int = Field(..., ge=0, le=100, description="Score de santé (0–100).")
    is_active: bool
    client_id: int | None = Field(None, description="ID du client propriétaire (si rattaché).")
    google_account_id: int | None = Field(None, description="Compte Google utilisé par le site.")
    ga4_error: str | None = Field(None, description="Code d'erreur de connexion GA4 pour la liste.")
    last_synced_at: datetime | None
    created_at: datetime

    # Métriques synthétiques agrégées (calculées à la volée, non stockées ici)
    # Présentes dans screen_3 : Visites totales 30j, Taux de rebond, Session moyenne
    total_visits: int | None = Field(
        None, description="Sessions totales sur les 30 derniers jours."
    )
    bounce_rate_pct: float | None = Field(
        None, description="Taux de rebond moyen en pourcentage (ex. 34.2)."
    )
    avg_session_duration_seconds: float | None = Field(
        None, description="Durée moyenne de session en secondes (ex. 134 = 2m 14s)."
    )

    model_config = {"from_attributes": True}


class SiteDashboardCard(BaseModel):
    """
    Card de tableau de bord par site – screen_4 'Vue d'ensemble des sites'.

    Affiche : score de santé, visites totales, tendance vs période précédente,
    et rattachement au client propriétaire.
    """
    id: int
    name: str
    status: SiteStatus
    health_score: int = Field(..., ge=0, le=100)
    total_visits: int | None
    trend_pct: float | None = Field(
        ..., description="Variation % vs la période précédente. Ex. +12.5 ou -4.1."
    )
    client_id: int | None = Field(None, description="ID du client propriétaire.")
    client_name: str | None = Field(None, description="Nom du client propriétaire.")
    ga4_error: str | None = None

    model_config = {"from_attributes": True}


class ClientGroupedOverview(BaseModel):
    """
    Vue d'ensemble groupée par client.
    Agrège les statistiques et la liste des sites pour chaque client.
    """
    client_id: int | None = Field(None, description="ID du client (null pour les sites sans client).")
    client_name: str = Field(..., description="Nom du client propriétaire.")
    sites_count: int = Field(..., description="Nombre total de sites pour ce client.")
    total_visits: int = Field(..., description="Total des visites cumulées pour ce client.")
    sites: list[SiteDashboardCard] = Field(default_factory=list, description="Liste des cards de sites du client.")

    model_config = {"from_attributes": True}


class SiteStatusUpdate(BaseModel):
    """
    Mise à jour manuelle du statut d'un site.
    Utilisé en interne par les tâches d'ingestion.
    """
    status: SiteStatus
    health_score: int = Field(..., ge=0, le=100)

