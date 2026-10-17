"""State anti-CSRF à usage unique et révocation du grant Google."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException, Request, Response
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.core.crypto import decrypt_value
from app.core.security import verify_token
from app.models.google_account import GoogleAccount
from app.models.google_oauth_state import GoogleOAuthState
from app.models.client import Client
from app.models.user import User

UTC = timezone.utc


class GoogleConnectionError(RuntimeError):
    """Code public stable, sans corps d'erreur ni token fournisseur."""
    def __init__(self, code: str, temporary: bool = False):
        self.code = code
        self.temporary = temporary
        super().__init__(code)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def state_cookie(state: str) -> str:
    return "qalam_google_oauth_" + digest(state)[:16]


async def issue_state(db, user: User, request: Request, response: Response, client_id: int) -> str:
    # La requête est déjà authentifiée par get_current_admin ; relire l'expiration
    # du JWT limite la preuve navigateur à cette session, sans copier le JWT en cookie.
    authorization = request.headers.get("authorization", "")
    token = authorization.partition(" ")[2]
    payload = verify_token(token)
    now = datetime.now(UTC)
    expiry = min(datetime.fromtimestamp(payload["exp"], UTC),
                 now + timedelta(seconds=settings.GOOGLE_OAUTH_STATE_TTL_SECONDS))
    state, browser_proof = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    await db.execute(delete(GoogleOAuthState).where(GoogleOAuthState.expires_at <= now))
    db.add(GoogleOAuthState(state_hash=digest(state), browser_hash=digest(browser_proof),
                           user_id=user.id, client_id=client_id, expires_at=expiry))
    await db.commit()
    response.set_cookie(state_cookie(state), browser_proof, httponly=True,
                        secure=settings.ENV == "production" or request.url.scheme == "https",
                        samesite="lax", path="/", max_age=max(1, int((expiry - now).total_seconds())))
    response.headers["Cache-Control"] = "no-store"
    return state


async def consume_state(db, request: Request, response: Response, state: str | None) -> int:
    invalid = HTTPException(400, "Demande OAuth invalide, expirée ou déjà utilisée. Relancez la connexion.")
    if not state or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state):
        raise invalid
    proof = request.cookies.get(state_cookie(state), "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", proof):
        raise invalid
    # DELETE RETURNING assure un seul gagnant, y compris entre workers distincts.
    result = await db.execute(delete(GoogleOAuthState).where(
        GoogleOAuthState.state_hash == digest(state),
        GoogleOAuthState.browser_hash == digest(proof),
        GoogleOAuthState.expires_at > datetime.now(UTC),
    ).returning(GoogleOAuthState.user_id, GoogleOAuthState.client_id))
    attempt = result.first()
    await db.commit()  # définitif même si Google refuse ou si l'échange échoue ensuite
    if attempt is None:
        raise invalid
    response.delete_cookie(state_cookie(state), path="/")
    response.headers["Cache-Control"] = "no-store"
    user = (await db.execute(select(User).where(User.id == attempt.user_id))).scalar_one_or_none()
    if user is None or not user.is_active or not user.is_admin:
        raise HTTPException(403, "La session administrateur ne permet plus cette connexion.")
    return attempt.client_id


async def revoke_account(db, account: GoogleAccount) -> None:
    # Persisté avant l'appel distant : en cas d'échec, aucun accès local n'est maintenu.
    account.is_active = False
    account.last_error = "revocation_pending"
    await db.commit()

    try:
        token = decrypt_value(account.refresh_token_encrypted) or decrypt_value(account.access_token_encrypted)
    except Exception:
        raise HTTPException(409, "Identifiants indéchiffrables. Révoquez l'accès dans Google puis réessayez.") from None
    if not token:
        raise HTTPException(409, "Identifiants absents. La révocation Google ne peut pas être confirmée.")
    try:
        async with httpx.AsyncClient(timeout=10.0) as http:
            result = await http.post("https://oauth2.googleapis.com/revoke", data={"token": token})
        # Un token invalide peut être seulement expiré : ce n'est pas une preuve
        # que tout le grant a été révoqué. Seul le succès fournisseur est confirmé.
        if result.status_code != 200:
            raise HTTPException(502, "Révocation Google non confirmée. Connexion désactivée ; réessayez la suppression.")
    except httpx.RequestError:
        raise HTTPException(503, "Google est indisponible. Connexion désactivée ; réessayez la suppression.") from None
    # Le grant Google est partagé par projet et compte Google, pas par client Qalam.
    await db.execute(update(GoogleAccount).where(
        GoogleAccount.google_email == account.google_email,
        GoogleAccount.id != account.id,
    ).values(is_active=False, last_error="provider_revoked"))
    await db.delete(account)
    await db.commit()


async def complete_authorization(db, request: Request, response: Response,
                                 state: str | None, code: str | None, error: str | None) -> dict:
    client_id = await consume_state(db, request, response, state)
    if error or not code:
        raise HTTPException(400, "Autorisation Google refusée ou annulée. Relancez la connexion.")
    client = (await db.execute(select(Client).where(Client.id == client_id).with_for_update())).scalar_one_or_none()
    if client is None:
        raise HTTPException(404, "Client introuvable.")
    try:
        async with httpx.AsyncClient(timeout=10.0) as http:
            result = await http.post("https://oauth2.googleapis.com/token", data={
                "code": code, "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI, "grant_type": "authorization_code",
            })
            if result.status_code != 200:
                raise HTTPException(400, "Échec de l'échange OAuth Google. Relancez la connexion.")
            data = result.json()
            access_token = data.get("access_token")
            raw_lifetime = data.get("expires_in", 0)
            if isinstance(raw_lifetime, bool) or not isinstance(raw_lifetime, (int, str)):
                raise ValueError("expiry response")
            lifetime = int(raw_lifetime)
            if not isinstance(access_token, str) or not access_token or lifetime <= 0:
                raise ValueError("token response")
            expiry = datetime.now(UTC) + timedelta(seconds=lifetime)
            scopes = data.get("scope", " ".join(settings.GOOGLE_OAUTH_SCOPES)).split()
            if "https://www.googleapis.com/auth/analytics.readonly" not in scopes:
                raise HTTPException(400, "Le consentement Google doit autoriser la lecture GA4.")
            identity = await http.get("https://www.googleapis.com/oauth2/v2/userinfo",
                                      headers={"Authorization": f"Bearer {access_token}"})
            if identity.status_code != 200:
                raise HTTPException(502, "Impossible de vérifier le compte Google. Relancez la connexion.")
            email = identity.json().get("email")
            if not isinstance(email, str) or not email or len(email) > 255:
                raise ValueError("identity response")
    except httpx.RequestError:
        raise HTTPException(503, "Google est indisponible. Relancez la connexion.") from None
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise HTTPException(502, "Réponse Google invalide. Relancez la connexion.") from None
    from app.core.crypto import encrypt_value

    account = (await db.execute(select(GoogleAccount).where(
        GoogleAccount.client_id == client_id, GoogleAccount.google_email == email,
    ).with_for_update())).scalar_one_or_none()
    refresh_token = data.get("refresh_token")
    if refresh_token is not None and (not isinstance(refresh_token, str) or not refresh_token):
        raise HTTPException(502, "Réponse Google invalide. Relancez la connexion.")
    if not refresh_token:
        try:
            refresh_token = decrypt_value(account.refresh_token_encrypted) if account and account.is_active else ""
        except Exception:
            refresh_token = ""
    if not refresh_token:
        raise HTTPException(400, "Google n'a pas fourni d'accès hors ligne. Relancez le consentement.")
    if account is None:
        account = GoogleAccount(client_id=client_id, google_email=email)
        db.add(account)
    account.access_token_encrypted = encrypt_value(access_token)
    account.refresh_token_encrypted = encrypt_value(refresh_token)
    account.token_expires_at = expiry
    account.scopes = ",".join(scopes)
    account.is_active = True
    account.last_error = None
    account.last_refreshed_at = datetime.now(UTC)
    await db.commit()
    return {"success": True, "client_id": client_id, "google_email": email,
            "message": "Compte Google connecté avec succès."}
