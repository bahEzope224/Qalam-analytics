"""Vérification quotidienne des connexions et dates d'expiration des domaines."""

import asyncio
import logging

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.hosting_account import HostingAccount
from app.services.hosting_domains import sync_account
from app.worker import celery_app

logger = logging.getLogger(__name__)


async def sync_all_accounts() -> dict[str, int]:
    # Une transaction par compte empêche l'échec d'un fournisseur de bloquer les autres.
    async with AsyncSessionLocal() as db:
        ids = (await db.execute(select(HostingAccount.id).order_by(HostingAccount.id))).scalars().all()
    result = {"checked": 0, "active": 0, "failed": 0}
    for account_id in ids:
        try:
            async with AsyncSessionLocal() as db:
                account = await db.get(HostingAccount, account_id)
                if account is None:
                    continue
                error = await sync_account(db, account)
                await db.commit()
            result["checked"] += 1
            result["failed" if error else "active"] += 1
        except Exception as exc:
            # Ne jamais journaliser les réponses fournisseurs ni les tokens.
            logger.error("Échec interne de la synchronisation du compte %s (%s)", account_id, type(exc).__name__)
            result["failed"] += 1
    return result


@celery_app.task(name="app.tasks.hosting_sync.sync_all_hosting_accounts", queue="default")
def sync_all_hosting_accounts() -> dict[str, int]:
    return asyncio.run(sync_all_accounts())
