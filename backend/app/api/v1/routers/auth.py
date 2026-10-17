"""
Router – Authentification.

Endpoints :
    POST /api/v1/auth/login    → connexion admin (email + password → JWT)
    POST /api/v1/auth/refresh  → renouveler l'access token via refresh token
    GET  /api/v1/auth/me       → infos de l'utilisateur connecté

Flux JWT :
    1. Le frontend appelle /login avec email + password.
    2. Le backend vérifie les credentials en base (bcrypt).
    3. Si OK → retourne un access_token (durée courte) + refresh_token (durée longue).
    4. Le frontend stocke les tokens et envoie l'access_token dans chaque requête :
           Authorization: Bearer <access_token>
    5. Quand l'access_token expire, le frontend utilise /refresh pour en obtenir un nouveau.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_current_user, get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_password,
    verify_token,
)
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenSchema, UserSchema

router = APIRouter()

# Schéma Bearer réutilisé pour l'endpoint /refresh (sans auto_error pour
# pouvoir renvoyer un message d'erreur personnalisé)
_bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# POST /login – obtenir un JWT
# ---------------------------------------------------------------------------

@router.post(
    "/login",
    response_model=TokenSchema,
    summary="Connexion administrateur",
    description=(
        "Vérifie email + mot de passe et retourne un access token JWT "
        "(courte durée) et un refresh token (longue durée). "
        "Le client doit envoyer l'access token dans chaque requête : "
        "Authorization: Bearer <token>."
    ),
)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenSchema:
   
    # 1. Chercher l'utilisateur en base de données
    result = await db.execute(select(User).where(User.email == payload.email))
    user: User | None = result.scalar_one_or_none()

    # 2. Vérifier que l'utilisateur existe ET que le mot de passe correspond
    #    (on ne dit PAS si c'est l'email ou le mot de passe qui est faux —
    #     cela évite l'énumération d'emails par un attaquant)
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou mot de passe incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Vérifier que le compte est actif
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce compte est désactivé. Contactez un administrateur.",
        )

    # 4. Créer les tokens JWT
    access_token = create_access_token(data={"sub": user.email})
    refresh_token = create_refresh_token(data={"sub": user.email})

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return TokenSchema(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


# ---------------------------------------------------------------------------
# POST /refresh – renouveler l'access token
# ---------------------------------------------------------------------------

@router.post(
    "/refresh",
    response_model=TokenSchema,
    summary="Renouveler l'access token",
    description=(
        "Échange un refresh token valide contre un nouvel access token. "
        "À appeler quand l'access token expire (réponse 401 du backend)."
    ),
)
async def refresh_token(
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> TokenSchema:

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token manquant.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Vérifier que c'est bien un refresh token (type="refresh" dans le payload)
    payload = verify_token(credentials.credentials, expected_type="refresh")
    email: str = payload["sub"]

    # Vérifier que l'utilisateur existe toujours en base
    result = await db.execute(select(User).where(User.email == email))
    user: User | None = result.scalar_one_or_none()

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utilisateur introuvable ou désactivé.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Générer un nouveau couple de tokens
    new_access_token = create_access_token(data={"sub": email})
    new_refresh_token = create_refresh_token(data={"sub": email})

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return TokenSchema(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
    )


# ---------------------------------------------------------------------------
# GET /me – infos de l'utilisateur connecté
# ---------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=UserSchema,
    summary="Profil de l'utilisateur connecté",
    description=(
        "Retourne les informations de l'utilisateur authentifié. "
        "Utile pour le frontend afin d'afficher le nom / email de l'admin."
    ),
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserSchema:
   
    return UserSchema(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
    )
