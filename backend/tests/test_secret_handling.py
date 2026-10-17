"""Régressions sur les corps d'erreur et logs susceptibles de révéler un secret."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient

from app.api.v1.dependencies import get_db
from app.services import google_oauth
from app.main import app
from app.services.ga4_client import GA4Client


def test_google_error_body_is_not_returned(monkeypatch):
    marker = "private-provider-token-sentinel"
    transport = SimpleNamespace(post=AsyncMock(return_value=SimpleNamespace(
        status_code=400, text=marker,
    )))
    context = AsyncMock()
    context.__aenter__.return_value = transport
    monkeypatch.setattr(google_oauth.httpx, "AsyncClient", Mock(return_value=context))
    # Le contrôle anti-rejeu est testé avec une vraie DB dans test_google_oauth_security.
    monkeypatch.setattr(google_oauth, "consume_state", AsyncMock(return_value=1))

    async def fake_db():
        result = Mock()
        result.scalar_one_or_none.return_value = SimpleNamespace(id=1)
        yield SimpleNamespace(execute=AsyncMock(return_value=result))

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = fake_db
    try:
        with TestClient(app, base_url="http://localhost") as client:
            response = client.get("/api/v1/clients/google/callback?code=test-code&state=1")
        assert response.status_code == 400
        assert marker not in response.text
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_ga4_logs_do_not_include_external_exception_body(caplog):
    marker = "private-google-token-sentinel"
    client = object.__new__(GA4Client)
    client.run_report = Mock(side_effect=RuntimeError(marker))
    assert client.test_connection() is False
    assert "RuntimeError" in caplog.text
    assert marker not in caplog.text
