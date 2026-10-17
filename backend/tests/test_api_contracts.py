"""Recette HTTP des contrats consommés par le frontend, sans accès DB ou Google."""

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest
from fastapi.testclient import TestClient

from app.api.v1.dependencies import get_current_admin, get_current_user, get_db
from app.api.v1.routers import overview
from app.main import app
from app.models.site import Site, SiteStatus
from app.services.aggregation import _period_windows
from app.services.ga4_client import GA4Client


CONTRACTS = json.loads(
    (Path(__file__).resolve().parents[2] / "tests/fixtures/api_contracts.json").read_text(
        encoding="utf-8"
    )
)


@pytest.fixture
def api(monkeypatch):
    """Exécuter les vrais routes/services/schémas avec les seules entrées externes simulées."""
    # Un vrai modèle Site conserve la résolution create_for_site utilisée en production.
    site = Site(**{
        key: value for key, value in CONTRACTS["site"].items()
        if key not in {"total_visits", "bounce_rate_pct", "avg_session_duration_seconds", "ga4_error"}
    })
    site.created_at = datetime(2026, 10, 13, 12, tzinfo=timezone.utc)
    site.status = SiteStatus.warning
    site.client = None
    result = Mock()
    result.scalars.return_value.all.return_value = [site]
    result.scalar_one_or_none.return_value = site
    db = SimpleNamespace(execute=AsyncMock(return_value=result))

    # Fournir 1800 sessions courantes contre 1600 de référence : tendance de +12,5 %.
    # Ce test porte sur le contrat ; les fenêtres temporelles sont une tâche séparée du rapport.
    ga4 = Mock()
    ga4.get_period_kpis.return_value = {
        "sessions": 1800,
        "bounce_rate": 0.342,
        "avg_session_duration": 134,
    }
    ga4.get_traffic_series.return_value = CONTRACTS["detail"]["traffic_series"]
    ga4.get_top_pages.return_value = CONTRACTS["detail"]["top_pages"]
    ga4.get_acquisition_sources.return_value = CONTRACTS["detail"]["acquisition_sources"]
    monkeypatch.setattr(GA4Client, "create_for_site", AsyncMock(return_value=ga4))

    async def fake_db():
        yield db

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = fake_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(is_admin=True)
    app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(is_admin=True)
    try:
        with TestClient(app, base_url="http://localhost") as client:
            yield client, db, site, ga4
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.parametrize("period", [7, 30, 90])
@pytest.mark.parametrize("path", ["/api/sites/overview", "/api/v1/sites/overview"])
def test_overview_alias_executes_without_query_object(api, path, period):
    client, db, _, ga4 = api
    ga4.get_period_kpis.side_effect = [
        {"sessions": 1800}, {"sessions": 1600},
        {"sessions": 1800}, {"sessions": 1600},
    ]
    alias = client.get(path, params={"period": period})
    canonical = client.get("/api/v1/overview/cards", params={"period": period})
    assert alias.status_code == canonical.status_code == 200
    assert alias.json() == canonical.json() == [CONTRACTS["card"]]
    # Sans client demandé, aucun paramètre de filtre client ne doit atteindre SQLAlchemy.
    assert db.execute.call_args_list[0].args[0].compile().params == {}


def test_overview_alias_explicitly_forwards_none(api, monkeypatch):
    client, db, _, _ = api
    handler = AsyncMock(return_value=[])
    monkeypatch.setattr(overview, "get_dashboard_cards", handler)
    assert client.get("/api/sites/overview?period=7&sort_by=sante").status_code == 200
    assert handler.await_args.kwargs["client_id"] is None
    assert handler.await_args.kwargs["period"] == 7
    assert handler.await_args.kwargs["sort_by"] == "sante"
    assert handler.await_args.kwargs["db"] is db


def test_dashboard_equal_periods_produce_zero_trend(api):
    """Le chemin du dashboard compare deux fenêtres égales et non chevauchantes."""
    client, _, _, ga4 = api
    ga4.get_period_kpis.side_effect = [
        {"sessions": 1000},
        {"sessions": 1000},
    ]

    response = client.get("/api/sites/overview?period=30")

    assert response.status_code == 200
    assert response.json()[0]["trend_pct"] == 0.0
    current, previous = _period_windows(30)
    assert ga4.get_period_kpis.call_args_list == [call(*current), call(*previous)]


@pytest.mark.parametrize("period", [7, 30, 90])
def test_list_and_detail_match_frontend_reference(api, period):
    client, _, _, ga4 = api
    ga4.get_period_kpis.side_effect = [
        {"sessions": 1800, "bounce_rate": 0.342, "avg_session_duration": 134},
        {"sessions": 1800, "bounce_rate": 0.342},
        {"sessions": 1600},
    ]
    listing = client.get(f"/api/sites/?period={period}")
    detail = client.get(f"/api/sites/1?period={period}")
    assert listing.status_code == detail.status_code == 200
    assert listing.json() == [CONTRACTS["site"]]
    assert detail.json() == {**CONTRACTS["detail"], "period_days": period}


@pytest.mark.parametrize("path", ["/api/sites/overview", "/api/v1/overview/cards"])
def test_overview_rejects_invalid_period(api, path):
    client, db, _, _ = api
    response = client.get(path, params={"period": 14})
    assert response.status_code == 400
    assert "7, 30 ou 90" in response.json()["detail"]
    db.execute.assert_not_awaited()


def test_offline_card_keeps_status_and_skips_google(api):
    client, _, site, ga4 = api
    site.status = SiteStatus.offline
    response = client.get("/api/sites/overview")
    assert response.status_code == 200
    assert response.json()[0]["status"] == "offline"
    assert response.json()[0]["total_visits"] == 0
    ga4.get_period_kpis.assert_not_called()


def test_google_error_returns_error_card(api):
    client, _, _, ga4 = api
    ga4.get_period_kpis.side_effect = RuntimeError("GA4 indisponible")
    response = client.get("/api/sites/overview")
    assert response.status_code == 200
    assert response.json()[0]["status"] == "error"
    assert response.json()[0]["health_score"] == 0


def test_create_site_returns_201_with_a_complete_contract(api):
    """Un ajout réussi doit fournir un corps JSON exploitable pour le rafraîchissement."""
    client, db, _, _ = api
    db.execute.return_value.scalar_one_or_none.return_value = None
    db.add = Mock()
    db.commit = AsyncMock()

    async def populate_database_fields(site):
        # Simuler les valeurs normalement affectées par PostgreSQL au refresh.
        site.id = 2
        site.is_active = True
        site.last_synced_at = None
        site.created_at = datetime(2026, 10, 15, 12, tzinfo=timezone.utc)

    db.refresh = AsyncMock(side_effect=populate_database_fields)

    response = client.post(
        "/api/sites/",
        json={
            "name": "Nouveau site",
            "url": "https://nouveau.example",
            "ga4_property_id": "987654321",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": 2,
        "name": "Nouveau site",
        "url": "https://nouveau.example",
        "ga4_property_id": "987654321",
        "status": "healthy",
        "health_score": 100,
        "is_active": True,
        "client_id": None,
        "google_account_id": None,
        "ga4_error": None,
        "last_synced_at": None,
        "created_at": "2026-10-15T12:00:00Z",
        "total_visits": None,
        "bounce_rate_pct": None,
        "avg_session_duration_seconds": None,
    }
    db.add.assert_called_once()
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once()


def test_settings_sites_exposes_the_current_client_for_the_edit_form(api):
    """Le sélecteur Client d'un site doit être initialisé avec le rattachement en base."""
    client, _, site, _ = api
    site.client_id = 42

    response = client.get("/api/settings/sites")

    assert response.status_code == 200
    assert response.json()[0]["client_id"] == 42


def test_create_site_duplicate_returns_explicit_conflict(api):
    """Un doublon doit être distingué d'un ajout réussi par un statut 409 stable."""
    client, _, _, _ = api

    response = client.post(
        "/api/sites/",
        json={
            "name": "Site existant",
            "url": "https://recette.example",
            "ga4_property_id": "123456789",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Un site avec cette URL ou cet ID GA4 existe déjà."
    }


def test_create_site_validation_error_uses_fastapi_detail_contract(api):
    """Les champs invalides doivent rester identifiables dans la réponse 422."""
    client, _, _, _ = api

    response = client.post(
        "/api/sites/",
        json={"name": "Site incomplet", "url": "https://incomplet.example"},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert any(error["loc"][-1] == "ga4_property_id" for error in detail)
