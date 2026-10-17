"""
Point d'entrée principal de la plateforme Analytics Interne.

Cette API FastAPI expose les indicateurs GA4 agrégés pour les sites
gérés par l'ESN, avec authentification JWT, versioning et documentation.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.services.google_oauth import GoogleConnectionError
import app.models  # noqa: F401 - Enregistre tous les modèles dans le registre SQLAlchemy
from app.api.v1.routers import auth, clients, overview, sites, settings as settings_router, reports, hosting


# ---------------------------------------------------------------------------
# Lifespan : startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestion du cycle de vie de l'application :
    - Startup  : initialisation de la connexion DB, cache, etc.
    - Shutdown : libération des ressources.
    """
    # --- STARTUP ---
    # TODO: initialiser la connexion DB (session SQLAlchemy async)
    # TODO: vérifier la disponibilité de l'API GA4
    print(f"🚀  Démarrage de '{settings.APP_NAME}' en mode '{settings.ENV}'")
    yield
    # --- SHUTDOWN ---
    print("🛑  Arrêt de l'application – libération des ressources.")


# ---------------------------------------------------------------------------
# Création de l'application
# ---------------------------------------------------------------------------

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "API interne de la plateforme Analytics. "
        "Expose les métriques GA4 agrégées pour tous les sites gérés par l'ESN."
    ),
    version=settings.API_VERSION,
    docs_url="/docs" if settings.ENV != "production" else None,
    redoc_url="/redoc" if settings.ENV != "production" else None,
    openapi_url="/openapi.json" if settings.ENV != "production" else None,
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Middlewares
# ---------------------------------------------------------------------------

# CORS – à restreindre aux origines du front-end en production
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Protection basique des hôtes acceptés (désactivé si wildcard '*' pour éviter les faux positifs)
if settings.ALLOWED_HOSTS and settings.ALLOWED_HOSTS != ["*"]:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.ALLOWED_HOSTS,
    )


# ---------------------------------------------------------------------------
# Handlers d'erreurs globaux
# ---------------------------------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request, exc):
    # Laisse passer les messages spécifiques des routes (ex: "Client introuvable")
    if exc.status_code == 404 and exc.detail == "Not Found":
        return JSONResponse(
            status_code=404,
            content={"detail": "Ressource introuvable.", "path": request.url.path},
            headers=exc.headers,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    # Pydantic inclut normalement la valeur reçue (mot de passe, token, JSON GA4).
    return JSONResponse(status_code=422, content={"detail": [
        {key: error[key] for key in ("loc", "msg", "type")}
        for error in exc.errors()
    ]})


@app.exception_handler(GoogleConnectionError)
async def google_connection_error_handler(request, exc):
    return JSONResponse(status_code=503 if exc.temporary else 409, content={
        "detail": "Google est temporairement indisponible." if exc.temporary
        else "La connexion Google doit être rétablie par un administrateur.",
        "code": exc.code,
    })


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur. Veuillez réessayer plus tard."},
    )


# ---------------------------------------------------------------------------
# Inclusion des routers versionnés
# ---------------------------------------------------------------------------

API_PREFIX = f"/api/{settings.API_VERSION}"

# Authentification — doit être enregistré en premier
app.include_router(
    auth.router,
    prefix=f"{API_PREFIX}/auth",
    tags=["Authentification"],
)

app.include_router(
    clients.router,
    prefix=f"{API_PREFIX}/clients",
    tags=["Clients"],
)

app.include_router(
    overview.router,
    prefix=f"{API_PREFIX}/overview",
    tags=["Vue d'ensemble"],
)

app.include_router(
    sites.router,
    prefix=f"{API_PREFIX}/sites",
    tags=["Sites"],
)

app.include_router(
    settings_router.router,
    prefix=f"{API_PREFIX}/settings",
    tags=["Paramètres"],
)

app.include_router(
    reports.router,
    prefix=f"{API_PREFIX}/reports",
    tags=["Rapports"],
)

# Connexions par client et inventaire des domaines ; aucun endpoint de mutation de domaine.
app.include_router(hosting.router, prefix=API_PREFIX, tags=["Domaines"])

# ---------------------------------------------------------------------------
# Inclusion des routers de compatibilité (sans /v1 pour le frontend)
# ---------------------------------------------------------------------------

app.include_router(
    sites.router,
    prefix="/api/sites",
    tags=["Sites (Compat)"],
)

app.include_router(
    settings_router.router,
    prefix="/api/settings",
    tags=["Paramètres (Compat)"],
)

app.include_router(
    clients.router,
    prefix="/api/clients",
    tags=["Clients (Compat)"],
)

app.include_router(
    reports.router,
    prefix="/api/reports",
    tags=["Rapports (Compat)"],
)


# ---------------------------------------------------------------------------
# Routes utilitaires (health check, version)
# ---------------------------------------------------------------------------

@app.get("/", tags=["Root"], summary="Vérification racine")
async def root():
    """Endpoint racine – confirme que l'API est opérationnelle."""
    return {
        "app": settings.APP_NAME,
        "version": settings.API_VERSION,
        "status": "running",
        "env": settings.ENV,
        "docs": "/docs" if settings.ENV != "production" else "désactivé en production",
    }


@app.get("/health", tags=["Health"], summary="Health check")
async def health_check():
    """
    Endpoint de santé utilisé par les outils de monitoring (Kubernetes, UptimeRobot…).
    Retourne 200 si l'API répond correctement.
    """
    # TODO: ajouter vérification de la connexion DB et disponibilité GA4
    return {"status": "healthy"}
