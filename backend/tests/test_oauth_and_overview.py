"""
Tests unitaires – Google OAuth Multi-Clients & Vue d'ensemble.
"""

import pytest
from app.core.crypto import encrypt_value, decrypt_value
from app.schemas.client import GoogleAccountSchema, GoogleAuthUrlResponse
from app.schemas.site import SiteDashboardCard, ClientGroupedOverview, SiteStatus


def test_encryption_roundtrip():
    """Vérifie que le chiffrement et le déchiffrement Fernet des tokens fonctionnent."""
    token = "ya29.a0AfH6SMB_secret_oauth_token_12345"
    encrypted = encrypt_value(token)
    assert encrypted != token
    assert decrypt_value(encrypted) == token


def test_schemas_google_account():
    """Vérifie la sérialisation des schémas Google OAuth."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    schema = GoogleAccountSchema(
        id=1,
        client_id=42,
        google_email="client@example.com",
        is_active=True,
        connected_at=now,
    )
    assert schema.client_id == 42
    assert schema.google_email == "client@example.com"


def test_schemas_site_card_and_grouped_overview():
    """Vérifie que SiteDashboardCard supporte client_id et client_name, et que ClientGroupedOverview s'instancie."""
    card = SiteDashboardCard(
        id=1,
        name="Certiskool.fr",
        status=SiteStatus.healthy,
        health_score=95,
        total_visits=1500,
        trend_pct=12.5,
        client_id=10,
        client_name="Acme Corp",
    )
    assert card.client_id == 10
    assert card.client_name == "Acme Corp"

    grouped = ClientGroupedOverview(
        client_id=10,
        client_name="Acme Corp",
        sites_count=1,
        total_visits=1500,
        sites=[card],
    )
    assert grouped.sites_count == 1
    assert grouped.total_visits == 1500
