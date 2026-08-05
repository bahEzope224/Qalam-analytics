"""
Router – Clients (Multi-tenant management).

GET    /api/v1/clients/                     → Liste des clients avec pagination et recherche
POST   /api/v1/clients/                     → Créer un client (admin)
GET    /api/v1/clients/{client_id}          → Détail d'un client avec ses sites rattachés
PATCH  /api/v1/clients/{client_id}          → Modifier un client (admin)
DELETE /api/v1/clients/{client_id}          → Supprimer un client (admin)
POST   /api/v1/clients/{client_id}/sites/{site_id}   → Associer un site existant au client
DELETE /api/v1/clients/{client_id}/sites/{site_id}   → Détacher un site du client
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.dependencies import (
    PaginationParams,
    get_current_admin,
    get_current_user,
    get_db,
)
from app.models.client import Client
from app.models.site import Site
from app.models.user import User
from app.schemas.client import (
    ClientCreate,
    ClientDetailSchema,
    ClientSchema,
    ClientUpdate,
)
from app.schemas.site import SiteSchema

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_client_or_404(client_id: int, db: AsyncSession) -> Client:
    """Charge un client par son ID ou lève une HTTP 404."""
    result = await db.execute(
        select(Client)
        .options(selectinload(Client.sites))
        .where(Client.id == client_id)
    )
    client = result.scalar_one_or_none()
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Client avec l'ID {client_id} introuvable.",
        )
    return client


# ---------------------------------------------------------------------------
# GET /api/v1/clients/ – Liste des clients
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=list[ClientSchema],
    summary="Liste des clients gérés",
    description="Retourne la liste paginée de tous les clients avec le nombre de sites rattachés.",
)
async def list_clients(
    search: str | None = Query(
        default=None,
        description="Recherche sur le nom ou l'email du client.",
    ),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ClientSchema]:
    """
    Liste des clients.
    Exécute une sous-requête pour compter les sites appartenant à chaque client.
    """
    # Sous-requête pour le nombre de sites
    sites_count_sub = (
        select(Site.client_id, func.count(Site.id).label("sites_count"))
        .group_by(Site.client_id)
        .subquery()
    )

    query = (
        select(Client, func.coalesce(sites_count_sub.c.sites_count, 0).label("sites_count"))
        .outerjoin(sites_count_sub, Client.id == sites_count_sub.c.client_id)
    )

    if search:
        query = query.where(
            Client.name.ilike(f"%{search}%") | Client.contact_email.ilike(f"%{search}%")
        )

    query = query.order_by(Client.name).offset(pagination.offset).limit(pagination.limit)
    result = await db.execute(query)

    response: list[ClientSchema] = []
    for client, count in result.tuples():
        response.append(
            ClientSchema(
                id=client.id,
                name=client.name,
                contact_email=client.contact_email,
                created_at=client.created_at,
                updated_at=client.updated_at,
                sites_count=count,
            )
        )

    return response


# ---------------------------------------------------------------------------
# POST /api/v1/clients/ – Créer un client
# ---------------------------------------------------------------------------

@router.post(
    "/",
    response_model=ClientSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un nouveau client",
    description="Ajoute un nouveau client en base. Réservé aux administrateurs.",
)
async def create_client(
    payload: ClientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> ClientSchema:
    """Création d'un client."""
    # Vérification d'unicité sur le nom (insensible à la casse)
    existing = await db.execute(
        select(Client).where(func.lower(Client.name) == payload.name.lower())
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Un client avec le nom '{payload.name}' existe déjà.",
        )

    client = Client(
        name=payload.name,
        contact_email=payload.contact_email,
    )
    db.add(client)
    await db.commit()
    await db.refresh(client)

    return ClientSchema(
        id=client.id,
        name=client.name,
        contact_email=client.contact_email,
        created_at=client.created_at,
        updated_at=client.updated_at,
        sites_count=0,
    )


# ---------------------------------------------------------------------------
# GET /api/v1/clients/{client_id} – Détail d'un client
# ---------------------------------------------------------------------------

@router.get(
    "/{client_id}",
    response_model=ClientDetailSchema,
    summary="Détail d'un client",
    description="Retourne les informations d'un client ainsi que la liste complète de ses sites rattachés.",
)
async def get_client_detail(
    client_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientDetailSchema:
    """Fiche détaillée d'un client."""
    client = await _get_client_or_404(client_id, db)

    site_schemas = [
        SiteSchema(
            id=s.id,
            name=s.name,
            url=s.url,
            ga4_property_id=s.ga4_property_id,
            status=s.status,
            health_score=s.health_score,
            is_active=s.is_active,
            client_id=s.client_id,
            last_synced_at=s.last_synced_at,
            created_at=s.created_at,
        )
        for s in client.sites
    ]

    return ClientDetailSchema(
        id=client.id,
        name=client.name,
        contact_email=client.contact_email,
        created_at=client.created_at,
        updated_at=client.updated_at,
        sites_count=len(client.sites),
        sites=site_schemas,
    )


# ---------------------------------------------------------------------------
# PATCH /api/v1/clients/{client_id} – Modifier un client
# ---------------------------------------------------------------------------

@router.patch(
    "/{client_id}",
    response_model=ClientSchema,
    summary="Modifier un client",
    description="Met à jour partiellement les informations d'un client. Réservé aux administrateurs.",
)
async def update_client(
    client_id: int,
    payload: ClientUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> ClientSchema:
    """Modification d'un client."""
    client = await _get_client_or_404(client_id, db)

    if payload.name is not None and payload.name.lower() != client.name.lower():
        existing = await db.execute(
            select(Client).where(func.lower(Client.name) == payload.name.lower())
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Un client avec le nom '{payload.name}' existe déjà.",
            )

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(client, field, value)

    await db.commit()
    await db.refresh(client)

    return ClientSchema(
        id=client.id,
        name=client.name,
        contact_email=client.contact_email,
        created_at=client.created_at,
        updated_at=client.updated_at,
        sites_count=len(client.sites),
    )


# ---------------------------------------------------------------------------
# DELETE /api/v1/clients/{client_id} – Supprimer un client
# ---------------------------------------------------------------------------

@router.delete(
    "/{client_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer un client",
    description=(
        "Supprime un client. Les sites rattachés conservent leur historique GA4 "
        "et voient leur client_id passer à null (déliaison)."
    ),
)
async def delete_client(
    client_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> None:
    """Suppression d'un client."""
    client = await _get_client_or_404(client_id, db)
    await db.delete(client)
    await db.commit()


# ---------------------------------------------------------------------------
# POST /api/v1/clients/{client_id}/sites/{site_id} – Associer un site
# ---------------------------------------------------------------------------

@router.post(
    "/{client_id}/sites/{site_id}",
    response_model=SiteSchema,
    summary="Associer un site existant à un client",
    description="Rattache un site existant à un client donné. Réservé aux administrateurs.",
)
async def associate_site_to_client(
    client_id: int,
    site_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> SiteSchema:
    """Association d'un site à un client."""
    client = await _get_client_or_404(client_id, db)

    result = await db.execute(select(Site).where(Site.id == site_id))
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Site avec l'ID {site_id} introuvable.",
        )

    site.client_id = client.id
    await db.commit()
    await db.refresh(site)

    return SiteSchema(
        id=site.id,
        name=site.name,
        url=site.url,
        ga4_property_id=site.ga4_property_id,
        status=site.status,
        health_score=site.health_score,
        is_active=site.is_active,
        client_id=site.client_id,
        last_synced_at=site.last_synced_at,
        created_at=site.created_at,
    )


# ---------------------------------------------------------------------------
# DELETE /api/v1/clients/{client_id}/sites/{site_id} – Détacher un site
# ---------------------------------------------------------------------------

@router.delete(
    "/{client_id}/sites/{site_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Détacher un site d'un client",
    description="Détache un site d'un client (met client_id à null). Réservé aux administrateurs.",
)
async def dissociate_site_from_client(
    client_id: int,
    site_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> None:
    """Dissociation d'un site."""
    await _get_client_or_404(client_id, db)

    result = await db.execute(
        select(Site).where(Site.id == site_id, Site.client_id == client_id)
    )
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Site ID {site_id} non trouvé ou non rattaché au client ID {client_id}.",
        )

    site.client_id = None
    await db.commit()
