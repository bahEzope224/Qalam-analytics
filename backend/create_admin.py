"""Créer l'admin sans identifiant embarqué ni mot de passe journalisé."""
import asyncio
import os
from getpass import getpass

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User


def admin_credentials() -> tuple[str, str, str]:
    email = TypeAdapter(EmailStr).validate_python(
        os.environ.get("ADMIN_EMAIL") or input("Email administrateur : ").strip()
    )
    password = os.environ.get("ADMIN_PASSWORD")
    if password is None:
        password = getpass("Mot de passe administrateur : ")
        if password != getpass("Confirmer le mot de passe : "):
            raise ValueError("Les mots de passe ne correspondent pas.")
    if len(password) < 12 or len(password.encode("utf-8")) > 72:
        raise ValueError("Le mot de passe doit contenir au moins 12 caractères et au plus 72 octets.")
    return email, password, os.environ.get("ADMIN_FULLNAME", "Administrateur Qalam")


async def create_admin() -> None:
    email, password, full_name = admin_credentials()
    engine = create_async_engine(settings.DATABASE_URL, echo=False, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions() as db:
            result = await db.execute(select(User).where(User.email == email))
            user = result.scalar_one_or_none()
            if user is None:
                user = User(email=email, full_name=full_name)
                db.add(user)
            user.hashed_password = hash_password(password)
            user.is_admin = True
            user.is_active = True
            await db.commit()
        print("Compte administrateur enregistré.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(create_admin())
