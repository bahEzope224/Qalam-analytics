"""Synchronisation en lecture seule des portefeuilles GoDaddy et Hostinger."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_value
from app.models.domain import Domain, DomainStatus
from app.models.hosting_account import HostingAccount, HostingAccountStatus, HostingProvider


@dataclass(frozen=True)
class ProviderDomain:
    name: str
    expiration_date: date | None


class ProviderSyncError(Exception):
    """Erreur sûre à afficher, sans réponse brute ni jeton du fournisseur."""

    def __init__(self, message: str, *, revoked: bool = False):
        super().__init__(message)
        self.revoked = revoked


def _parse_domain(item: dict, expiration_key: str) -> ProviderDomain | None:
    # Hostinger peut renvoyer un domaine gratuit non encore réclamé (nom null).
    raw_name = item.get("domain")
    if raw_name is None:
        return None
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise ProviderSyncError("Réponse de domaines invalide du fournisseur.")
    name = raw_name.strip().lower().rstrip(".")
    if len(name) > 255 or "." not in name or any(char.isspace() for char in name):
        raise ProviderSyncError("Réponse de domaines invalide du fournisseur.")
    raw_expiration = item.get(expiration_key)
    try:
        expiration = date.fromisoformat(raw_expiration[:10]) if raw_expiration else None
    except (TypeError, ValueError):
        raise ProviderSyncError("Date d'expiration invalide du fournisseur.") from None
    return ProviderDomain(name, expiration)


def _domain_status(expiration: date | None, today: date) -> DomainStatus:
    if expiration is None:
        return DomainStatus.unknown
    if expiration < today:
        return DomainStatus.expired
    if expiration <= today + timedelta(days=30):
        return DomainStatus.expiring_soon
    return DomainStatus.active


async def _get_page(client: httpx.AsyncClient, url: str, token: str, params: dict | None = None) -> list:
    try:
        response = await client.get(
            url, params=params,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
    except httpx.RequestError:
        raise ProviderSyncError("Fournisseur temporairement inaccessible.") from None
    if response.status_code in (401, 403):
        raise ProviderSyncError("Jeton refusé ou accès aux domaines insuffisant.", revoked=True)
    if response.status_code != 200:
        raise ProviderSyncError("Vérification impossible auprès du fournisseur.")
    try:
        payload = response.json()
    except ValueError:
        raise ProviderSyncError("Réponse invalide du fournisseur.") from None
    if not isinstance(payload, list):
        raise ProviderSyncError("Réponse de domaines invalide du fournisseur.")
    return payload


async def fetch_provider_domains(provider: HostingProvider, token: str) -> list[ProviderDomain]:
    """Lit toutes les pages avant toute mutation locale, pour éviter une liste partielle."""
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
        if provider == HostingProvider.hostinger:
            pages = [await _get_page(client, "https://developers.hostinger.com/api/domains/v1/portfolio", token)]
            expiration_key = "expires_at"
        else:
            pages = []
            marker = None
            for _ in range(1000):
                params = {"limit": 100}
                if marker:
                    params["marker"] = marker
                page = await _get_page(client, "https://api.godaddy.com/v1/domains", token, params)
                pages.append(page)
                if len(page) < 100:
                    break
                marker = page[-1].get("domain") if isinstance(page[-1], dict) else None
                if not marker:
                    raise ProviderSyncError("Pagination invalide du fournisseur.")
            else:
                raise ProviderSyncError("Limite de pagination du fournisseur atteinte.")
            expiration_key = "expires"
    domains = {}
    for page in pages:
        for item in page:
            if not isinstance(item, dict):
                raise ProviderSyncError("Réponse de domaines invalide du fournisseur.")
            domain = _parse_domain(item, expiration_key)
            if domain:
                domains[domain.name] = domain
    return list(domains.values())


async def sync_account(db: AsyncSession, account: HostingAccount) -> str | None:
    """Conserve les anciens domaines si la lecture échoue ; enregistre chaque vérification."""
    now = datetime.now(timezone.utc)
    account.last_checked_at = now
    try:
        fetched = await fetch_provider_domains(account.provider, decrypt_value(account.api_token_encrypted))
        names = {item.name for item in fetched}
        # Un domaine déjà attaché à un autre compte ne doit jamais être transféré implicitement.
        existing = (await db.execute(select(Domain).where(Domain.name.in_(names)))).scalars().all() if names else []
        if any(domain.hosting_account_id != account.id for domain in existing):
            raise ProviderSyncError("Un domaine est déjà attribué à une autre connexion.")
        by_name = {domain.name: domain for domain in existing}
        owned = (await db.execute(select(Domain).where(Domain.hosting_account_id == account.id))).scalars().all()
        for item in fetched:
            domain = by_name.get(item.name)
            if domain is None:
                domain = Domain(hosting_account_id=account.id, name=item.name)
                db.add(domain)
            domain.expiration_date = item.expiration_date
            domain.status = _domain_status(item.expiration_date, now.date())
            domain.last_synced_at = now
        for domain in owned:
            if domain.name not in names:
                await db.delete(domain)
        account.status = HostingAccountStatus.active
        return None
    except ProviderSyncError as exc:
        account.status = HostingAccountStatus.revoked if exc.revoked else HostingAccountStatus.error
        return str(exc)
