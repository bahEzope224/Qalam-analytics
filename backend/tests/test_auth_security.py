"""Vraies routes HTTP et vrais JWT ; seule la base externe est remplacée."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from pydantic import ValidationError

from app.api.v1.dependencies import get_db
from app.core.config import Settings, settings
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.main import app
from app.models.user import User


@pytest.fixture
def auth_api():
    user = User(id=1, email="admin@example.com", full_name="Admin", is_active=True,
                is_admin=True, hashed_password=hash_password("test-password-for-admin"))
    db = SimpleNamespace(add=Mock(), commit=AsyncMock(), refresh=AsyncMock())

    async def execute(statement):
        result = Mock()
        entity = statement.column_descriptions[0]["entity"]
        result.scalar_one_or_none.return_value = user if entity is User else None
        result.tuples.return_value = []
        result.scalars.return_value.all.return_value = []
        return result

    db.execute = AsyncMock(side_effect=execute)

    async def refresh(record):
        record.id = 10
        record.created_at = record.updated_at = datetime.now(timezone.utc)

    db.refresh.side_effect = refresh

    async def fake_db():
        yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = fake_db
    try:
        with TestClient(app, base_url="http://localhost") as client:
            yield client, user, db
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.parametrize("path", [
    "/api/v1/auth/me", "/api/v1/clients/", "/api/clients/", "/api/v1/sites/",
    "/api/sites/", "/api/v1/overview/", "/api/v1/overview/cards",
    "/api/v1/overview/grouped", "/api/v1/settings/ga4", "/api/settings/ga4",
    "/api/v1/reports/export", "/api/reports/export",
])
def test_anonymous_visitor_is_refused_without_database_queries(auth_api, path):
    client, _, db = auth_api
    response = client.get(path)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    db.execute.assert_not_awaited()
    db.add.assert_not_called()


def test_admin_can_login_use_management_and_refresh(auth_api):
    client, user, db = auth_api
    assert settings.AUTH_ENABLED is True
    login = client.post("/api/v1/auth/login", json={
        "email": user.email, "password": "test-password-for-admin",
    })
    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"
    tokens = login.json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == user.email
    assert "hashed_password" not in me.json()
    assert client.get("/api/v1/clients/", headers=headers).status_code == 200
    created = client.post("/api/v1/clients/", headers=headers, json={"name": "Client sécurisé"})
    assert created.status_code == 201
    db.commit.assert_awaited()
    refreshed = client.post("/api/v1/auth/refresh", headers={
        "Authorization": "Bearer " + tokens["refresh_token"],
    })
    assert refreshed.status_code == 200
    assert refreshed.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/auth/me", headers={
        "Authorization": "Bearer " + refreshed.json()["access_token"],
    }).status_code == 200


@pytest.mark.parametrize("token_kind", ["invalid", "expired", "refresh", "no-expiry"])
def test_invalid_access_tokens_are_rejected(auth_api, token_kind):
    client, user, db = auth_api
    token = {
        "invalid": lambda: "not-a-jwt",
        "expired": lambda: create_access_token({"sub": user.email}, timedelta(seconds=-10)),
        "refresh": lambda: create_refresh_token({"sub": user.email}),
        "no-expiry": lambda: jwt.encode({"sub": user.email, "type": "access"},
                                       settings.SECRET_KEY, algorithm=settings.ALGORITHM),
    }[token_kind]()
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    db.execute.assert_not_awaited()


def test_login_errors_and_admin_permissions(auth_api):
    client, user, db = auth_api
    assert client.post("/api/v1/auth/login", json={
        "email": user.email, "password": "wrong-password",
    }).status_code == 401
    headers = {"Authorization": "Bearer " + create_access_token({"sub": user.email})}
    user.is_admin = False
    assert client.post("/api/v1/clients/", headers=headers,
                       json={"name": "Refusé"}).status_code == 403
    db.add.assert_not_called()
    user.is_active = False
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={
        "Authorization": "Bearer " + create_refresh_token({"sub": user.email}),
    }).status_code == 401


def test_validation_does_not_echo_password(auth_api):
    client, _, _ = auth_api
    response = client.post("/api/v1/auth/login", json={"email": "bad", "password": "xyz"})
    assert response.status_code == 422
    assert "xyz" not in response.text
    assert all("input" not in error for error in response.json()["detail"])


@pytest.mark.parametrize("method,path,payload", [
    ("post", "/api/v1/clients/", {"name": "Interdit"}),
    ("delete", "/api/v1/clients/1", None),
    ("post", "/api/settings/ga4", {"credentials_json": "private-credential"}),
    ("post", "/api/v1/reports/generate", {"period_days": 30}),
])
def test_anonymous_writes_are_refused(auth_api, method, path, payload):
    client, _, db = auth_api
    options = {"json": payload} if payload is not None else {}
    assert client.request(method, path, **options).status_code == 401
    db.execute.assert_not_awaited()
    db.add.assert_not_called()


def test_deleted_user_cannot_use_old_tokens(auth_api):
    client, user, db = auth_api
    result = Mock()
    result.scalar_one_or_none.return_value = None
    db.execute.side_effect = None
    db.execute.return_value = result
    headers = {"Authorization": "Bearer " + create_access_token({"sub": user.email})}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": user.email, "password": "test-password-for-admin",
    }).status_code == 401


@pytest.mark.parametrize("secret", ["", "short", " " * 40,
                                     "changeme-in-production-use-a-long-random-string"])
def test_unsafe_keys_are_rejected_without_echoing_input(secret):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, SECRET_KEY=secret)
    assert "input_value" not in str(error.value)


def test_missing_key_and_disabled_auth_are_rejected(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, SECRET_KEY="test-only-valid-key-for-configuration", AUTH_ENABLED=False)


def test_key_is_not_changed_or_exposed_in_settings_repr():
    key = "test-only-valid-key-for-configuration"
    config = Settings(_env_file=None, SECRET_KEY=key)
    assert config.AUTH_ENABLED is True
    assert config.SECRET_KEY == key
    assert key not in repr(config)
