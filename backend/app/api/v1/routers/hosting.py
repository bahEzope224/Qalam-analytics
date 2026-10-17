"""Connexions registrar par client et inventaire de domaines en lecture seule."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_current_admin, get_current_user, get_db
from app.core.crypto import encrypt_value
from app.models.client import Client
from app.models.domain import Domain
from app.models.hosting_account import HostingAccount
from app.models.user import User
from app.schemas.hosting import DomainRead, HostingAccountCreate, HostingAccountRead, HostingAccountUpdate
from app.services.hosting_domains import sync_account

router = APIRouter()


async def _client(db: AsyncSession, client_id: int) -> None:
    if await db.get(Client, client_id) is None:
        raise HTTPException(404, "Client introuvable.")


async def _account(db: AsyncSession, client_id: int, account_id: int) -> HostingAccount:
    await _client(db, client_id)
    account = await db.get(HostingAccount, account_id)
    if account is None or account.client_id != client_id:
        raise HTTPException(404, "Connexion introuvable pour ce client.")
    return account


async def _read_account(db: AsyncSession, account: HostingAccount, sync_error: str | None = None) -> HostingAccountRead:
    count = await db.scalar(select(func.count(Domain.id)).where(Domain.hosting_account_id == account.id))
    return HostingAccountRead(
        id=account.id, client_id=account.client_id, provider=account.provider,
        label=account.label, status=account.status, last_checked_at=account.last_checked_at,
        created_at=account.created_at, domains_count=count or 0, sync_error=sync_error,
    )


@router.get("/clients/{client_id}/hosting-accounts", response_model=list[HostingAccountRead])
async def list_accounts(client_id: int, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)):
    await _client(db, client_id)
    accounts = (await db.execute(select(HostingAccount).where(HostingAccount.client_id == client_id)
                                 .order_by(HostingAccount.provider, HostingAccount.id))).scalars().all()
    return [await _read_account(db, account) for account in accounts]


@router.post("/clients/{client_id}/hosting-accounts", response_model=HostingAccountRead, status_code=201)
async def create_account(client_id: int, payload: HostingAccountCreate,
                         db: AsyncSession = Depends(get_db), _: User = Depends(get_current_admin)):
    await _client(db, client_id)
    # Le jeton n'existe en base que sous forme Fernet ; le schéma de sortie l'omet.
    account = HostingAccount(client_id=client_id, provider=payload.provider, label=payload.label,
                             api_token_encrypted=encrypt_value(payload.api_token.get_secret_value()))
    db.add(account)
    await db.flush()
    error = await sync_account(db, account)
    await db.flush()
    return await _read_account(db, account, error)


@router.patch("/clients/{client_id}/hosting-accounts/{account_id}", response_model=HostingAccountRead)
async def replace_account_token(client_id: int, account_id: int, payload: HostingAccountUpdate,
                                db: AsyncSession = Depends(get_db), _: User = Depends(get_current_admin)):
    account = await _account(db, client_id, account_id)
    account.label = payload.label
    account.api_token_encrypted = encrypt_value(payload.api_token.get_secret_value())
    error = await sync_account(db, account)
    await db.flush()
    return await _read_account(db, account, error)


@router.post("/clients/{client_id}/hosting-accounts/{account_id}/sync", response_model=HostingAccountRead)
async def verify_account(client_id: int, account_id: int,
                         db: AsyncSession = Depends(get_db), _: User = Depends(get_current_admin)):
    account = await _account(db, client_id, account_id)
    error = await sync_account(db, account)
    await db.flush()
    return await _read_account(db, account, error)


@router.delete("/clients/{client_id}/hosting-accounts/{account_id}", status_code=204)
async def remove_account(client_id: int, account_id: int,
                         db: AsyncSession = Depends(get_db), _: User = Depends(get_current_admin)):
    account = await _account(db, client_id, account_id)
    await db.delete(account)
    return Response(status_code=204)


@router.get("/domains", response_model=list[DomainRead])
async def list_domains(client_id: int | None = Query(default=None, ge=1),
                       db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)):
    if client_id is not None:
        await _client(db, client_id)
    query = select(Domain, HostingAccount).join(HostingAccount).order_by(Domain.name)
    if client_id is not None:
        query = query.where(HostingAccount.client_id == client_id)
    rows = (await db.execute(query)).all()
    return [DomainRead(id=domain.id, client_id=account.client_id, hosting_account_id=account.id,
                       provider=account.provider, name=domain.name,
                       expiration_date=domain.expiration_date, status=domain.status,
                       last_synced_at=domain.last_synced_at) for domain, account in rows]
