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

import urllib.parse
from datetime import datetime, timezone
import httpx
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
from app.core.config import settings
from app.core.crypto import encrypt_value
from app.models.client import Client
from app.models.google_account import GoogleAccount
from app.models.site import Site
from app.models.user import User
from app.schemas.client import (
    ClientCreate,
    ClientDetailSchema,
    ClientSchema,
    ClientUpdate,
    GoogleAccountSchema,
    GoogleAuthUrlResponse,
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


# ---------------------------------------------------------------------------
# Google OAuth par Client (GA4 Multi-Clients)
# ---------------------------------------------------------------------------

@router.get(
    "/{client_id}/google/auth-url",
    response_model=GoogleAuthUrlResponse,
    summary="Générer l'URL de consentement Google OAuth pour un client",
    description=(
        "Génère l'URL de redirection Google OAuth 2.0 avec les scopes GA4 requis. "
        "Le client_id est encapsulé dans le paramètre state pour lier le compte au retour."
    ),
)
async def get_google_auth_url(
    client_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> GoogleAuthUrlResponse:
    """Génère l'URL de redirection vers l'écran de consentement Google OAuth."""
    await _get_client_or_404(client_id, db)

    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GOOGLE_CLIENT_ID non configuré dans le backend.",
        )

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(settings.GOOGLE_OAUTH_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": str(client_id),
    }
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
    return GoogleAuthUrlResponse(auth_url=auth_url)


@router.get(
    "/google/callback",
    summary="Callback Google OAuth",
    description=(
        "Reçoit le code d'autorisation Google OAuth, échange le code contre les tokens, "
        "chiffre les identifiants avec Fernet et enregistre le compte Google pour le client ciblé."
    ),
)
async def google_oauth_callback(
    code: str = Query(..., description="Code d'autorisation retourné par Google."),
    state: str = Query(..., description="ID du client cible encapsulé dans le state."),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Callback OAuth Google : échange de tokens et chiffrement au repos."""
    try:
        client_id = int(state)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Paramètre state invalide (doit correspondre à l'ID client).",
        )

    client = await _get_client_or_404(client_id, db)

    # 1. Échange du code contre les tokens
    async with httpx.AsyncClient() as http_client:
        token_resp = await http_client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Erreur d'échange de token Google: {token_resp.text}",
            )

        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")

        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Aucun access_token reçu de Google.",
            )

        # 2. Récupération de l'email du compte Google
        userinfo_resp = await http_client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_resp.status_code == 200:
            userinfo = userinfo_resp.json()
            google_email = userinfo.get("email", f"client_{client_id}@google.com")
        else:
            google_email = f"client_{client_id}@google.com"

    # 3. Enregistrement ou mise à jour chiffrée
    res = await db.execute(
        select(GoogleAccount).where(
            GoogleAccount.client_id == client_id,
            GoogleAccount.google_email == google_email,
        )
    )
    account = res.scalar_one_or_none()

    if account:
        account.access_token_encrypted = encrypt_value(access_token)
        if refresh_token:
            account.refresh_token_encrypted = encrypt_value(refresh_token)
        account.is_active = True
        account.last_refreshed_at = datetime.now(timezone.utc)
    else:
        # Si aucun refresh_token n'a été renvoyé (re-consentement), utiliser une chaîne vide chiffrée
        refresh_token_str = refresh_token or ""
        account = GoogleAccount(
            client_id=client_id,
            google_email=google_email,
            access_token_encrypted=encrypt_value(access_token),
            refresh_token_encrypted=encrypt_value(refresh_token_str),
            scopes=",".join(settings.GOOGLE_OAUTH_SCOPES),
            is_active=True,
        )
        db.add(account)

    await db.commit()
    return {
        "success": True,
        "message": f"Compte Google ({google_email}) connecté avec succès pour le client '{client.name}'.",
        "client_id": client.id,
        "google_email": google_email,
    }


@router.get(
    "/{client_id}/google/accounts",
    response_model=list[GoogleAccountSchema],
    summary="Lister les comptes Google connectés d'un client",
    description="Retourne la liste des connexions Google OAuth actives pour ce client.",
)
async def list_client_google_accounts(
    client_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[GoogleAccountSchema]:
    """Liste les comptes Google connectés du client."""
    await _get_client_or_404(client_id, db)
    result = await db.execute(
        select(GoogleAccount).where(GoogleAccount.client_id == client_id)
    )
    return list(result.scalars().all())


@router.delete(
    "/{client_id}/google/accounts/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer / Déconnecter un compte Google d'un client",
    description="Supprime la connexion OAuth et révoque l'accès aux métriques associées.",
)
async def delete_client_google_account(
    client_id: int,
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin),
) -> None:
    """Supprime un compte Google lié."""
    await _get_client_or_404(client_id, db)
    result = await db.execute(
        select(GoogleAccount).where(
            GoogleAccount.id == account_id,
            GoogleAccount.client_id == client_id,
        )
    )
    account = result.scalar_one_or_none()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compte Google ID {account_id} introuvable pour le client {client_id}.",
        )

    await db.delete(account)
    await db.commit()

