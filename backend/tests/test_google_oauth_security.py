"""Recette OAuth avec vrais HTTP, JWT et transactions SQLite ; Google seul est simulé."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from google.auth.exceptions import RefreshError, TransportError
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.requests import Request
from starlette.responses import Response

from app.api.v1.dependencies import get_db
from app.core.config import settings
from app.core.crypto import decrypt_value, encrypt_value
from app.core.security import create_access_token
from app.db.base import Base
from app.main import app
from app.models import Client, GoogleAccount, GoogleOAuthState, Site, User
from app.services import google_oauth
from app.services.ga4_client import GA4Client, OAuthCredentials

UTC = timezone.utc
HTTPClient = httpx.AsyncClient
READ_SCOPE = "https://www.googleapis.com/auth/analytics.readonly"


@pytest_asyncio.fixture
async def oauth(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret")
    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "oauth.db").as_posix())

    @event.listens_for(engine.sync_engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        db.add_all([
            User(id=1, email="admin@example.com", is_active=True, is_admin=True, hashed_password="unused"),
            Client(id=1, name="Client un"), Client(id=2, name="Client deux"),
        ])
        await db.commit()
        db.add(Site(id=1, client_id=1, name="Site", url="https://example.com", ga4_property_id="123"))
        await db.commit()

    async def database():
        async with sessions() as db:
            try:
                yield db
                await db.commit()
            except Exception:
                await db.rollback()
                raise

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = database
    transport = httpx.ASGITransport(app=app)
    client = HTTPClient(transport=transport, base_url="https://backend.example.com")
    fake = SimpleNamespace(
        calls=[], token_status=200, revoke_status=200, userinfo_status=200,
        token_data={"access_token": "private-access", "refresh_token": "private-refresh",
                    "expires_in": 3600, "scope": READ_SCOPE},
        revoke_data={}, network_error=False,
    )

    def google(request):
        fake.calls.append(request)
        if fake.network_error:
            raise httpx.ConnectError("private-error-body", request=request)
        if request.url.path == "/token":
            return httpx.Response(fake.token_status, json=fake.token_data)
        if request.url.path == "/oauth2/v2/userinfo":
            return httpx.Response(fake.userinfo_status, json={"email": "google@example.com"})
        if request.url.path == "/revoke":
            return httpx.Response(fake.revoke_status, json=fake.revoke_data)
        raise AssertionError("Unexpected Google endpoint")

    monkeypatch.setattr(google_oauth.httpx, "AsyncClient", lambda **kw: HTTPClient(
        transport=httpx.MockTransport(google), **kw,
    ))
    monkeypatch.setattr("app.services.ga4_client.BetaAnalyticsDataClient", Mock())
    env = SimpleNamespace(client=client, sessions=sessions, google=fake, transport=transport,
                          headers={"Authorization": "Bearer " + create_access_token({"sub": "admin@example.com"})})
    try:
        yield env
    finally:
        await client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        await engine.dispose()


async def begin(oauth, client_id=1, prefix="/api/v1/clients"):
    response = await oauth.client.get(f"{prefix}/{client_id}/google/auth-url", headers=oauth.headers)
    assert response.status_code == 200, response.text
    state = parse_qs(urlsplit(response.json()["auth_url"]).query)["state"][0]
    return state, response


async def callback(oauth, state, **kw):
    return await oauth.client.get("/api/v1/clients/google/callback", params={"state": state, "code": "test-code", **kw})


async def stored_account(oauth, **values):
    data = dict(client_id=1, google_email="google@example.com", is_active=True,
                access_token_encrypted=encrypt_value("private-access"),
                refresh_token_encrypted=encrypt_value("private-refresh"), scopes=READ_SCOPE,
                token_expires_at=datetime.now(UTC) + timedelta(hours=1))
    data.update(values)
    async with oauth.sessions() as db:
        record = GoogleAccount(**data)
        db.add(record)
        await db.commit()
        return record.id


@pytest.mark.asyncio
async def test_state_is_random_browser_bound_and_expires_with_admin_session(oauth):
    oauth.headers = {"Authorization": "Bearer " + create_access_token(
        {"sub": "admin@example.com"}, timedelta(seconds=60),
    )}
    first, response = await begin(oauth)
    second, _ = await begin(oauth)
    assert first != second and len(first) == 43
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" in cookie
    assert response.headers["cache-control"] == "no-store"
    async with oauth.sessions() as db:
        row = await db.get(GoogleOAuthState, google_oauth.digest(first))
        assert row.user_id == row.client_id == 1
        assert row.browser_hash != oauth.client.cookies.get(google_oauth.state_cookie(first))
        assert datetime.now(UTC).replace(tzinfo=None) < row.expires_at < (datetime.now(UTC) + timedelta(seconds=61)).replace(tzinfo=None)


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["missing_cookie", "wrong_cookie", "tampered_state", "old_id", "expired"])
async def test_invalid_state_never_contacts_google(oauth, mutation):
    state, _ = await begin(oauth)
    if mutation == "missing_cookie":
        oauth.client.cookies.clear()
    elif mutation == "wrong_cookie":
        oauth.client.cookies.clear()
        oauth.client.cookies.set(google_oauth.state_cookie(state), "x" * 43)
    elif mutation == "tampered_state":
        state = "x" * 43
    elif mutation == "old_id":
        state = "1"
    else:
        async with oauth.sessions() as db:
            await db.execute(update(GoogleOAuthState).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
            await db.commit()
    assert (await callback(oauth, state)).status_code == 400
    assert oauth.google.calls == []


@pytest.mark.asyncio
async def test_other_browser_cannot_complete_flow(oauth):
    state, _ = await begin(oauth)
    async with HTTPClient(transport=oauth.transport, base_url="https://backend.example.com") as other:
        assert (await other.get("/api/v1/clients/google/callback", params={"state": state, "code": "test"})).status_code == 400
    assert (await callback(oauth, state)).status_code == 200


@pytest.mark.asyncio
async def test_callback_stores_expiry_encrypted_tokens_and_rejects_replay(oauth):
    state, _ = await begin(oauth, client_id=2, prefix="/api/clients")
    response = await callback(oauth, state)
    assert response.status_code == 200, response.text
    assert response.json()["client_id"] == 2
    assert "private-access" not in response.text and "private-refresh" not in response.text
    async with oauth.sessions() as db:
        account = (await db.execute(select(GoogleAccount))).scalar_one()
        assert account.client_id == 2
        assert account.access_token_encrypted != "private-access"
        assert decrypt_value(account.refresh_token_encrypted) == "private-refresh"
        assert account.token_expires_at > datetime.now(UTC).replace(tzinfo=None) + timedelta(minutes=59)
        assert await db.get(GoogleOAuthState, google_oauth.digest(state)) is None
    calls = len(oauth.google.calls)
    assert (await callback(oauth, state)).status_code == 400
    assert len(oauth.google.calls) == calls


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["denied", "exchange", "network", "identity", "no_expiry", "no_refresh", "no_scope"])
async def test_failed_callback_consumes_state_without_storing_account(oauth, failure):
    state, _ = await begin(oauth)
    kwargs = {}
    if failure == "denied":
        kwargs["error"] = "access_denied"
    elif failure == "exchange":
        oauth.google.token_status = 400
        oauth.google.token_data = {"error": "private-provider-error"}
    elif failure == "network":
        oauth.google.network_error = True
    elif failure == "identity":
        oauth.google.userinfo_status = 500
    elif failure == "no_scope":
        oauth.google.token_data["scope"] = "openid"
    else:
        oauth.google.token_data.pop("expires_in" if failure == "no_expiry" else "refresh_token")
    response = await callback(oauth, state, **kwargs)
    assert response.status_code in (400, 502, 503), response.text
    assert "private-provider-error" not in response.text
    assert (await callback(oauth, state)).status_code == 400
    async with oauth.sessions() as db:
        assert (await db.execute(select(GoogleAccount))).scalars().all() == []


@pytest.mark.asyncio
async def test_reconsent_keeps_existing_refresh_when_google_omits_it(oauth):
    account_id = await stored_account(oauth)
    oauth.google.token_data.pop("refresh_token")
    state, _ = await begin(oauth)
    assert (await callback(oauth, state)).status_code == 200
    async with oauth.sessions() as db:
        assert decrypt_value((await db.get(GoogleAccount, account_id)).refresh_token_encrypted) == "private-refresh"


@pytest.mark.asyncio
async def test_admin_disabled_before_callback_is_refused(oauth):
    state, _ = await begin(oauth)
    async with oauth.sessions() as db:
        await db.execute(update(User).values(is_admin=False))
        await db.commit()
    assert (await callback(oauth, state)).status_code == 403
    assert not oauth.google.calls


@pytest.mark.asyncio
async def test_atomic_consume_has_only_one_winner(oauth):
    state, _ = await begin(oauth)
    proof = oauth.client.cookies.get(google_oauth.state_cookie(state))

    async def consume():
        request = Request({"type": "http", "headers": [(b"cookie", f"{google_oauth.state_cookie(state)}={proof}".encode())]})
        async with oauth.sessions() as db:
            try:
                return await google_oauth.consume_state(db, request, Response(), state)
            except Exception as exc:
                return getattr(exc, "status_code", None)

    assert sorted(await asyncio.gather(consume(), consume())) == [1, 400]


@pytest.mark.asyncio
@pytest.mark.parametrize("expiry", ["fresh", "expired", "unknown"])
async def test_credentials_receive_expiry_and_refresh_is_persisted(oauth, monkeypatch, expiry):
    account_id = await stored_account(oauth, token_expires_at={
        "fresh": datetime.now(UTC) + timedelta(hours=1),
        "expired": datetime.now(UTC) - timedelta(seconds=1), "unknown": None,
    }[expiry])
    refreshed = []

    def refresh(credentials, request):
        refreshed.append(True)
        credentials.token = "new-access"
        credentials._refresh_token = "rotated-refresh"
        credentials.expiry = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1)

    monkeypatch.setattr(OAuthCredentials, "refresh", refresh)
    async with oauth.sessions() as db:
        site = await db.get(Site, 1)
        ga4 = await GA4Client.create_for_site(site, db)
        assert ga4._credentials.expiry is not None
        assert bool(refreshed) == (expiry != "fresh")
    if refreshed:
        async with oauth.sessions() as db:
            account = await db.get(GoogleAccount, account_id)
            assert decrypt_value(account.access_token_encrypted) == "new-access"
            assert decrypt_value(account.refresh_token_encrypted) == "rotated-refresh"
            assert account.last_refreshed_at and account.token_expires_at and account.last_error is None


@pytest.mark.asyncio
@pytest.mark.parametrize("temporary", [True, False])
async def test_refresh_failures_never_fall_back_and_are_visible(oauth, monkeypatch, caplog, temporary):
    account_id = await stored_account(oauth, token_expires_at=datetime.now(UTC) - timedelta(seconds=1))
    error = TransportError("private-refresh-body") if temporary else RefreshError("private-refresh-body")
    monkeypatch.setattr(OAuthCredentials, "refresh", Mock(side_effect=error))
    fallback = Mock()
    monkeypatch.setattr(GA4Client, "create", fallback)
    response = await oauth.client.get("/api/v1/overview/cards", headers=oauth.headers)
    assert response.status_code == 200, response.text
    assert response.json()[0]["ga4_error"] == ("refresh_unavailable" if temporary else "reconnect_required")
    fallback.assert_not_called()
    assert "private-refresh-body" not in response.text + caplog.text
    async with oauth.sessions() as db:
        account = await db.get(GoogleAccount, account_id)
        assert account.is_active is temporary
        assert account.last_error == response.json()[0]["ga4_error"]


@pytest.mark.asyncio
async def test_successful_revocation_is_sent_to_google_then_deleted(oauth, monkeypatch):
    account_id = await stored_account(oauth)
    sibling_id = await stored_account(oauth, client_id=2)
    async with oauth.sessions() as db:
        await db.execute(update(Site).values(google_account_id=account_id))
        await db.commit()
    response = await oauth.client.delete(f"/api/v1/clients/1/google/accounts/{account_id}", headers=oauth.headers)
    assert response.status_code == 204, response.text
    request = oauth.google.calls[0]
    assert request.url.path == "/revoke" and request.method == "POST"
    assert not request.url.query
    assert parse_qs(request.content.decode()) == {"token": ["private-refresh"]}
    async with oauth.sessions() as db:
        assert await db.get(GoogleAccount, account_id) is None
        assert (await db.get(GoogleAccount, sibling_id)).last_error == "provider_revoked"
        site = await db.get(Site, 1)
        assert site.google_account_id is None
        fallback = Mock()
        monkeypatch.setattr(GA4Client, "create", fallback)
        with pytest.raises(google_oauth.GoogleConnectionError):
            await GA4Client.create_for_site(site, db)
        fallback.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["server", "network"])
async def test_failed_revocation_retains_disabled_connection_for_retry(oauth, failure):
    account_id = await stored_account(oauth)
    oauth.google.revoke_status = 500
    oauth.google.network_error = failure == "network"
    path = f"/api/v1/clients/1/google/accounts/{account_id}"
    response = await oauth.client.delete(path, headers=oauth.headers)
    assert response.status_code == (503 if failure == "network" else 502)
    async with oauth.sessions() as db:
        account = await db.get(GoogleAccount, account_id)
        assert account is not None and not account.is_active
        assert account.last_error == "revocation_pending"
    oauth.google.revoke_status = 200
    oauth.google.network_error = False
    assert (await oauth.client.delete(path, headers=oauth.headers)).status_code == 204


@pytest.mark.asyncio
async def test_invalid_token_does_not_claim_confirmed_revocation(oauth):
    account_id = await stored_account(oauth)
    oauth.google.revoke_status = 400
    oauth.google.revoke_data = {"error": "invalid_token"}
    assert (await oauth.client.delete(f"/api/clients/1/google/accounts/{account_id}", headers=oauth.headers)).status_code == 502
    async with oauth.sessions() as db:
        assert (await db.get(GoogleAccount, account_id)).last_error == "revocation_pending"


@pytest.mark.asyncio
async def test_inactive_account_requires_new_refresh_on_reconsent(oauth):
    await stored_account(oauth, is_active=False, last_error="reconnect_required")
    oauth.google.token_data.pop("refresh_token")
    state, _ = await begin(oauth)
    assert (await callback(oauth, state)).status_code == 400


@pytest.mark.asyncio
async def test_deleting_client_cannot_bypass_provider_revocation(oauth):
    account_id = await stored_account(oauth)
    assert (await oauth.client.delete("/api/v1/clients/1", headers=oauth.headers)).status_code == 409
    assert not oauth.google.calls
    assert (await oauth.client.delete(f"/api/v1/clients/1/google/accounts/{account_id}", headers=oauth.headers)).status_code == 204
    assert (await oauth.client.delete("/api/v1/clients/1", headers=oauth.headers)).status_code == 204


@pytest.mark.asyncio
async def test_revocation_cannot_target_another_client_account(oauth):
    account_id = await stored_account(oauth, client_id=2)
    assert (await oauth.client.delete(f"/api/v1/clients/1/google/accounts/{account_id}", headers=oauth.headers)).status_code == 404
    assert not oauth.google.calls


@pytest.mark.asyncio
async def test_account_without_refresh_cannot_silently_continue(oauth):
    await stored_account(oauth, refresh_token_encrypted=encrypt_value(""), token_expires_at=None)
    response = await oauth.client.get("/api/v1/sites/1/realtime", headers=oauth.headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_client_connection_missing_is_not_replaced_by_global_credentials(oauth):
    response = await oauth.client.get("/api/v1/sites/1", headers=oauth.headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_unconnected_site_remains_visible_in_sites_list(oauth):
    """Un site nouvellement créé reste administrable avant le consentement Google."""
    response = await oauth.client.get("/api/sites/?period=30", headers=oauth.headers)
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Site"
    assert response.json()[0]["ga4_error"] == "reconnect_required"
    assert response.json()[0]["total_visits"] is None
    cards = await oauth.client.get("/api/sites/overview?period=30", headers=oauth.headers)
    assert cards.status_code == 200
    assert cards.json()[0]["ga4_error"] == "reconnect_required"
    assert cards.json()[0]["total_visits"] is None


@pytest.mark.asyncio
async def test_one_unconnected_client_does_not_hide_another_clients_metrics(oauth, monkeypatch):
    await stored_account(oauth, client_id=2)
    async with oauth.sessions() as db:
        db.add(Site(id=2, client_id=2, name="Rif", url="https://rif.example", ga4_property_id="456"))
        await db.commit()
    monkeypatch.setattr(GA4Client, "get_period_kpis", lambda *_: {
        "sessions": 42, "bounce_rate": 0.1, "avg_session_duration": 60,
    })

    listing = await oauth.client.get("/api/sites/?period=30", headers=oauth.headers)
    assert listing.status_code == 200
    rows = {row["name"]: row for row in listing.json()}
    assert rows["Site"]["ga4_error"] == "reconnect_required"
    assert rows["Rif"]["total_visits"] == 42

    cards = await oauth.client.get("/api/sites/overview?period=30", headers=oauth.headers)
    assert cards.status_code == 200
    card_rows = {row["name"]: row for row in cards.json()}
    assert card_rows["Site"]["total_visits"] is None
    assert card_rows["Rif"]["total_visits"] == 42


@pytest.mark.asyncio
async def test_two_clients_select_only_their_own_google_account(oauth):
    first_id = await stored_account(oauth, client_id=1)
    second_id = await stored_account(oauth, client_id=2)
    wrong = await oauth.client.patch(
        "/api/v1/sites/1", headers=oauth.headers,
        json={"google_account_id": second_id},
    )
    assert wrong.status_code == 409
    chosen = await oauth.client.patch(
        "/api/v1/sites/1", headers=oauth.headers,
        json={"google_account_id": first_id},
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["google_account_id"] == first_id

    moved = await oauth.client.post(
        "/api/v1/clients/2/sites/1", headers=oauth.headers,
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["client_id"] == 2
    assert moved.json()["google_account_id"] is None
    assert (await oauth.client.patch(
        "/api/v1/sites/1", headers=oauth.headers,
        json={"google_account_id": first_id},
    )).status_code == 409
    assert (await oauth.client.patch(
        "/api/v1/sites/1", headers=oauth.headers,
        json={"google_account_id": second_id},
    )).status_code == 200


@pytest.mark.asyncio
async def test_each_client_uses_its_own_token_for_ga4(oauth):
    await stored_account(oauth, client_id=1, access_token_encrypted=encrypt_value("atlas-access"))
    await stored_account(oauth, client_id=2, access_token_encrypted=encrypt_value("rif-access"))
    async with oauth.sessions() as db:
        db.add(Site(id=2, client_id=2, name="Rif", url="https://rif.example", ga4_property_id="456"))
        await db.commit()
    async with oauth.sessions() as db:
        atlas = await GA4Client.create_for_site(await db.get(Site, 1), db)
        rif = await GA4Client.create_for_site(await db.get(Site, 2), db)
    assert atlas._credentials.token == "atlas-access"
    assert rif._credentials.token == "rif-access"


@pytest.mark.asyncio
async def test_browser_callback_reports_success_without_tokens(oauth):
    state, _ = await begin(oauth)
    response = await oauth.client.get(
        "/api/v1/clients/google/callback",
        params={"state": state, "code": "test-code"},
        headers={"Accept": "text/html"},
    )
    assert response.status_code == 200
    assert "qalam:google-oauth" in response.text
    assert "private-access" not in response.text
    assert "private-refresh" not in response.text


@pytest.mark.asyncio
async def test_no_anonymous_or_non_admin_authorization_url(oauth):
    assert (await oauth.client.get("/api/v1/clients/1/google/auth-url")).status_code == 401
    async with oauth.sessions() as db:
        await db.execute(update(User).values(is_admin=False))
        await db.commit()
    assert (await oauth.client.get("/api/v1/clients/1/google/auth-url", headers=oauth.headers)).status_code == 403
