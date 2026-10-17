"""Parcours HTTP des connexions registrar, avec fournisseurs simulés uniquement."""

from datetime import date, timedelta
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.dependencies import get_db
from app.core.crypto import decrypt_value
from app.core.security import create_access_token
from app.db.base import Base
from app.main import app
from app.models import Client, User
from app.models.hosting_account import HostingAccount
from app.services import hosting_domains


@pytest_asyncio.fixture
async def hosting(tmp_path, monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "hosting.db").as_posix())

    @event.listens_for(engine.sync_engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        db.add_all([
            User(id=1, email="admin@example.com", is_active=True, is_admin=True, hashed_password="unused"),
            Client(id=1, name="Un"), Client(id=2, name="Deux"),
        ])
        await db.commit()

    async def database():
        async with sessions() as db:
            try:
                yield db
                await db.commit()
            except Exception:
                await db.rollback()
                raise

    responses = {"godaddy": [], "hostinger": []}
    calls = []

    def provider(request):
        calls.append(request)
        name = "godaddy" if request.url.host == "api.godaddy.com" else "hostinger"
        return responses[name].pop(0)

    original_client = httpx.AsyncClient
    monkeypatch.setattr(hosting_domains.httpx, "AsyncClient", lambda **kw: original_client(
        transport=httpx.MockTransport(provider), **kw,
    ))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = database
    client = original_client(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
    env = SimpleNamespace(client=client, sessions=sessions, responses=responses, calls=calls,
                          headers={"Authorization": "Bearer " + create_access_token({"sub": "admin@example.com"})})
    try:
        yield env
    finally:
        await client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        await engine.dispose()


@pytest.mark.asyncio
async def test_two_clients_encrypted_tokens_read_only_domains_and_expiration(hosting):
    soon = (date.today() + timedelta(days=10)).isoformat()
    hosting.responses["godaddy"].append(httpx.Response(200, json=[
        {"domain": "One.example", "expires": soon + "T00:00:00Z"},
    ]))
    hosting.responses["hostinger"].append(httpx.Response(200, json=[
        {"domain": "two.example", "expires_at": "2035-01-01T00:00:00Z"},
        {"domain": None, "expires_at": None},
    ]))
    for client_id, provider, token in [(1, "godaddy", "gd-secret"), (2, "hostinger", "hs-secret")]:
        response = await hosting.client.post(f"/api/v1/clients/{client_id}/hosting-accounts",
            json={"provider": provider, "api_token": token}, headers=hosting.headers)
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "active" and response.json()["domains_count"] == 1
        assert response.json()["last_checked_at"]
        assert token not in response.text and "encrypted" not in response.text
    assert hosting.calls[0].headers["Authorization"] == "Bearer gd-secret"
    assert hosting.calls[1].headers["Authorization"] == "Bearer hs-secret"
    async with hosting.sessions() as db:
        accounts = (await db.execute(select(HostingAccount).order_by(HostingAccount.id))).scalars().all()
        assert [decrypt_value(a.api_token_encrypted) for a in accounts] == ["gd-secret", "hs-secret"]
        assert all("secret" not in a.api_token_encrypted for a in accounts)
    first = await hosting.client.get("/api/v1/domains?client_id=1", headers=hosting.headers)
    second = await hosting.client.get("/api/v1/domains?client_id=2", headers=hosting.headers)
    assert [d["name"] for d in first.json()] == ["one.example"]
    assert first.json()[0]["status"] == "expiring_soon"
    assert [d["name"] for d in second.json()] == ["two.example"]
    assert (await hosting.client.post("/api/v1/domains", json={}, headers=hosting.headers)).status_code == 405
    assert (await hosting.client.get("/api/v1/domains")).status_code == 401


@pytest.mark.asyncio
async def test_failed_sync_keeps_domains_then_replacement_recovers(hosting):
    url = "/api/v1/clients/1/hosting-accounts"
    hosting.responses["godaddy"].append(httpx.Response(200, json=[{"domain": "keep.example", "expires": None}]))
    created = await hosting.client.post(url, json={"provider": "godaddy", "api_token": "old-token"}, headers=hosting.headers)
    account_id = created.json()["id"]
    hosting.responses["godaddy"].append(httpx.Response(401, json={"message": "private provider error"}))
    failed = await hosting.client.post(f"{url}/{account_id}/sync", headers=hosting.headers)
    assert failed.status_code == 200 and failed.json()["status"] == "revoked"
    assert "private" not in failed.text
    assert [item["name"] for item in (await hosting.client.get("/api/v1/domains", headers=hosting.headers)).json()] == ["keep.example"]
    hosting.responses["godaddy"].append(httpx.Response(200, json=[{"domain": "new.example", "expires": None}]))
    replaced = await hosting.client.patch(f"{url}/{account_id}", json={"api_token": "new-token", "label": "renouvelé"}, headers=hosting.headers)
    assert replaced.json()["status"] == "active"
    assert [item["name"] for item in (await hosting.client.get("/api/v1/domains", headers=hosting.headers)).json()] == ["new.example"]
    assert (await hosting.client.post(f"/api/v1/clients/2/hosting-accounts/{account_id}/sync", headers=hosting.headers)).status_code == 404


@pytest.mark.asyncio
async def test_provider_network_error_does_not_expose_exception(hosting):
    hosting.responses["hostinger"].append(httpx.Response(500, text="private upstream detail"))
    response = await hosting.client.post("/api/v1/clients/1/hosting-accounts",
        json={"provider": "hostinger", "api_token": "secret"}, headers=hosting.headers)
    assert response.status_code == 201 and response.json()["status"] == "error"
    assert "private" not in response.text and "secret" not in response.text


@pytest.mark.asyncio
async def test_godaddy_pagination_collects_all_pages_before_saving(hosting):
    first_page = [{"domain": f"site-{index}.example", "expires": None} for index in range(100)]
    hosting.responses["godaddy"].extend([
        httpx.Response(200, json=first_page),
        httpx.Response(200, json=[{"domain": "last.example", "expires": "2035-02-03T00:00:00Z"}]),
    ])
    response = await hosting.client.post("/api/v1/clients/1/hosting-accounts",
        json={"provider": "godaddy", "api_token": "token"}, headers=hosting.headers)
    assert response.status_code == 201 and response.json()["domains_count"] == 101
    assert hosting.calls[1].url.params["marker"] == "site-99.example"
    assert len((await hosting.client.get("/api/v1/domains?client_id=1", headers=hosting.headers)).json()) == 101


@pytest.mark.asyncio
async def test_remove_connection_removes_its_domains_locally(hosting):
    hosting.responses["hostinger"].append(httpx.Response(200, json=[
        {"domain": "remove.example", "expires_at": None},
    ]))
    url = "/api/v1/clients/1/hosting-accounts"
    created = await hosting.client.post(url, json={"provider": "hostinger", "api_token": "token"}, headers=hosting.headers)
    assert created.status_code == 201
    removed = await hosting.client.delete(f"{url}/{created.json()['id']}", headers=hosting.headers)
    assert removed.status_code == 204
    assert (await hosting.client.get("/api/v1/domains", headers=hosting.headers)).json() == []
