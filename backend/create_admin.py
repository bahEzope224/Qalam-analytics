"""
Script utilitaire – Création du compte administrateur.

Usage :
    cd backend
    python create_admin.py

Ce script crée (ou met à jour) le compte admin en base de données.
À lancer UNE SEULE FOIS après la première migration Alembic.

Le mot de passe est haché avec bcrypt avant d'être stocké —
il ne sera JAMAIS visible en clair dans la base.
"""

import asyncio
import os
import sys
import bcrypt

# Ajoute le répertoire courant au PYTHONPATH pour les imports relatifs
sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.user import User


def _hash(plain_password: str) -> str:
    """Hache le mot de passe avec bcrypt natif (sans passlib)."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Personnalise ces valeurs avant de lancer le script
ADMIN_EMAIL    = "yassine1admin@qalam.com"
ADMIN_PASSWORD = "Admin1234!"       
ADMIN_FULLNAME = "Administrateur Qalam"


# ---------------------------------------------------------------------------
# Logique principale
# ---------------------------------------------------------------------------

async def create_admin() -> None:
    """Crée ou met à jour le compte administrateur en base de données."""

    # 1. Connexion à la base
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async with AsyncSessionLocal() as db:
        # 2. Vérifier si l'admin existe déjà
        result = await db.execute(select(User).where(User.email == ADMIN_EMAIL))
        existing_user: User | None = result.scalar_one_or_none()

        if existing_user:
            # Mise à jour du mot de passe si l'admin existe déjà
            existing_user.hashed_password = _hash(ADMIN_PASSWORD)
            existing_user.is_admin = True
            existing_user.is_active = True
            await db.commit()
            print(f"✅  Compte admin MIS À JOUR : {ADMIN_EMAIL}")
        else:
            # Création du nouveau compte admin
            admin = User(
                email=ADMIN_EMAIL,
                full_name=ADMIN_FULLNAME,
                hashed_password=_hash(ADMIN_PASSWORD),
                is_active=True,
                is_admin=True,
            )
            db.add(admin)
            await db.commit()
            print(f"✅  Compte admin CRÉÉ : {ADMIN_EMAIL}")

        print(f"📧  Email    : {ADMIN_EMAIL}")
        print(f"🔑  Password : {ADMIN_PASSWORD}")
        print()
        print("⚠️  IMPORTANT : Changez ce mot de passe après la première connexion !")

    await engine.dispose()


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    asyncio.run(create_admin())
