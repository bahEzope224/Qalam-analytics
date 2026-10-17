"""
Router – Vue d'ensemble (dashboard global & multi-clients).

GET /api/v1/overview/        → KPIs globaux (filtrable par client_id)
GET /api/v1/overview/cards   → Cards par site (filtrable par client_id)
GET /api/v1/overview/grouped → Vue d'ensemble groupée par client

Correspond au screen_4 : 'Vue d'ensemble des sites' et aux spécifications V4.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.dependencies import get_current_user, get_db
from app.models.site import Site, SiteStatus
from app.models.user import User
from app.schemas.metrics import GlobalMetrics
from app.schemas.site import ClientGroupedOverview, SiteDashboardCard
from app.services.aggregation import AggregationService, compute_trend
from app.services.ga4_client import GA4Client
from app.services.google_oauth import GoogleConnectionError

router = APIRouter()


# ---------------------------------------------------------------------------
# GET /api/v1/overview/ – KPIs globaux (filtrables par client)
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=GlobalMetrics,
    summary="KPIs globaux (filtrables par client)",
    description=(
        "Retourne les métriques agrégées sur l'ensemble des sites actifs ou "
        "filtrées pour un client spécifique (visites cumulées, taux de rebond moyen, sites actifs). "
        "Période : 7, 30 ou 90 jours."
    ),
)
async def get_overview(
    period: int = Query(
        default=30,
        description="Période d'analyse en jours (7, 30 ou 90).",
    ),
    client_id: int | None = Query(
        default=None,
        description="Filtrer les KPIs pour un client spécifique.",
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GlobalMetrics:
    if period not in (7, 30, 90):
        raise HTTPException(status_code=400, detail="La période doit être de 7, 30 ou 90 jours.")
    
    query = select(Site).where(Site.is_active == True)  # noqa: E712
    if client_id is not None:
        query = query.where(Site.client_id == client_id)

    result = await db.execute(query)
    sites = result.scalars().all()

    service = AggregationService(db)
    return await service.get_global_metrics(sites=list(sites), period_days=period)


# ---------------------------------------------------------------------------
# GET /api/v1/overview/cards – Cards par site (grille screen_4 & filtrable)
# ---------------------------------------------------------------------------

@router.get(
    "/cards",
    response_model=list[SiteDashboardCard],
    summary="Cards de tableau de bord par site (filtrables par client)",
    description=(
        "Retourne une card par site avec : score de santé, visites totales, "
        "tendance vs période précédente et informations du client propriétaire. "
        "Filtrable par période (7j / 30j / 90j) et par client_id."
    ),
)
async def get_dashboard_cards(
    period: int = Query(default=30),
    client_id: int | None = Query(
        default=None,
        description="Filtrer les cards pour un client spécifique.",
    ),
    sort_by: Literal["trafic", "tendance", "sante"] = Query(
        default="trafic",
        description="Critère de tri : 'trafic', 'tendance' ou 'sante'.",
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SiteDashboardCard]:
    if period not in (7, 30, 90):
        raise HTTPException(status_code=400, detail="La période doit être de 7, 30 ou 90 jours.")
  
    query = select(Site).options(selectinload(Site.client)).where(Site.is_active == True)  # noqa: E712
    if client_id is not None:
        query = query.where(Site.client_id == client_id)

    result = await db.execute(query)
    sites = result.scalars().all()

    from app.services.aggregation import _period_windows
    # Deux fenêtres de N jours consécutives empêchent de recompter la période actuelle.
    (start, end), (prev_start, prev_end) = _period_windows(period)

    cards: list[SiteDashboardCard] = []
    for site in sites:
        client_name = site.client.name if site.client else None

        if site.status == SiteStatus.offline:
            cards.append(SiteDashboardCard(
                id=site.id,
                name=site.name,
                status=site.status,
                health_score=site.health_score,
                total_visits=0,
                trend_pct=0.0,
                client_id=site.client_id,
                client_name=client_name,
            ))
            continue

        try:
            client = await GA4Client.create_for_site(site=site, db=db)
            kpis_cur = client.get_period_kpis(start, end)
            kpis_pre = client.get_period_kpis(prev_start, prev_end)
            trend = compute_trend(kpis_cur["sessions"], kpis_pre["sessions"])

            cards.append(SiteDashboardCard(
                id=site.id,
                name=site.name,
                status=site.status,
                health_score=site.health_score,
                total_visits=kpis_cur["sessions"],
                trend_pct=trend,
                client_id=site.client_id,
                client_name=client_name,
            ))
        except GoogleConnectionError as exc:
            # Une connexion absente concerne ce site, pas toutes les cartes du dashboard.
            cards.append(SiteDashboardCard(
                id=site.id,
                name=site.name,
                status=site.status,
                health_score=site.health_score,
                total_visits=None,
                trend_pct=None,
                client_id=site.client_id,
                client_name=client_name,
                ga4_error=exc.code,
            ))
        except Exception:
            cards.append(SiteDashboardCard(
                id=site.id,
                name=site.name,
                status=SiteStatus.error,
                health_score=0,
                total_visits=0,
                trend_pct=0.0,
                client_id=site.client_id,
                client_name=client_name,
            ))

    # Tri
    sort_keys = {
        "trafic":   lambda c: c.total_visits if c.total_visits is not None else -1,
        "tendance": lambda c: c.trend_pct if c.trend_pct is not None else float("-inf"),
        "sante":    lambda c: c.health_score,
    }
    cards.sort(key=sort_keys[sort_by], reverse=True)
    return cards


# ---------------------------------------------------------------------------
# GET /api/v1/overview/grouped – Vue d'ensemble groupée par client
# ---------------------------------------------------------------------------

@router.get(
    "/grouped",
    response_model=list[ClientGroupedOverview],
    summary="Vue d'ensemble groupée par client",
    description=(
        "Retourne les statistiques et la liste des sites regroupés par client. "
        "Permet une vue consolidée par entreprise cliente."
    ),
)
async def get_grouped_overview(
    period: int = Query(default=30, description="Période en jours (7, 30 ou 90)."),
    client_id: int | None = Query(
        default=None,
        description="Limiter le regroupement à un client spécifique.",
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ClientGroupedOverview]:
    """Regroupe les cards de sites par client avec totaux calculés."""
    cards = await get_dashboard_cards(
        period=period,
        client_id=client_id,
        sort_by="trafic",
        db=db,
        current_user=current_user,
    )

    grouped_map: dict[int | None, list[SiteDashboardCard]] = {}
    client_names: dict[int | None, str] = {}

    for card in cards:
        cid = card.client_id
        grouped_map.setdefault(cid, []).append(card)
        if cid not in client_names:
            client_names[cid] = card.client_name or "Sans client assigné"

    grouped_results: list[ClientGroupedOverview] = []
    for cid, site_cards in grouped_map.items():
        grouped_results.append(
            ClientGroupedOverview(
                client_id=cid,
                client_name=client_names[cid],
                sites_count=len(site_cards),
                total_visits=sum(c.total_visits or 0 for c in site_cards),
                sites=site_cards,
            )
        )

    # Tri par total de visites décroissant
    grouped_results.sort(key=lambda g: g.total_visits, reverse=True)
    return grouped_results
