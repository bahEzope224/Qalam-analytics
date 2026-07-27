"""
Modèle SQLAlchemy – HostingAccount.

Représente un compte d'hébergement/registrar (GoDaddy, Hostinger) connecté
par un client, via un token API saisi manuellement — ces fournisseurs ne
proposent pas de flux OAuth tiers (cahier des charges technique V4, section 2).

Nindohost est volontairement absent de HostingProvider : aucune API publique
documentée à ce jour, intégration mise au point mort à la demande du tuteur
de stage (26/07/2026).
"""

import enum
from datetime import datetime

from sqlalchemy import String, DateTime, Enum, func, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class HostingProvider(str, enum.Enum):
    """
    Fournisseurs d'hébergement/domaines supportés.

    Nindohost n'est pas listé : mis au point mort faute d'API publique
    documentée. Ajouter une nouvelle valeur ici nécessitera une migration
    Alembic dédiée (ALTER TYPE ... ADD VALUE côté PostgreSQL).
    """
    godaddy = "godaddy"
    hostinger = "hostinger"


class HostingAccountStatus(str, enum.Enum):
    """Statut de la connexion au fournisseur d'hébergement."""
    active = "active"
    error = "error"
    revoked = "revoked"


class HostingAccount(Base):
    """
    Table `hosting_accounts` – Comptes d'hébergement connectés par client.

    Columns:
        id                   : Clé primaire.
        client_id            : Client propriétaire du compte connecté.
        provider             : Fournisseur (godaddy | hostinger).
        label                : Nom donné à la connexion par l'admin (optionnel).
        api_token_encrypted  : Token API du client, chiffré (Fernet).
        status               : Statut courant (active / error / revoked).
        last_checked_at      : Dernière vérification de validité du token.
        created_at           : Date de connexion.

    Relationships:
        client   : Client propriétaire (N→1).
        domains  : Noms de domaine gérés via ce compte (1→N).

    Sécurité :
        api_token_encrypted ne doit JAMAIS être exposé tel quel dans les
        schémas Pydantic de sortie, ni logué. Déchiffrer uniquement côté
        service, au moment de l'appel à l'API du fournisseur — voir
        app.core.crypto.decrypt_value().
    """

    __tablename__ = "hosting_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    client_id: Mapped[int] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )

    provider: Mapped[HostingProvider] = mapped_column(
        Enum(HostingProvider, name="hosting_provider"), nullable=False
    )
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)

    api_token_encrypted: Mapped[str] = mapped_column(String(1024), nullable=False)

    status: Mapped[HostingAccountStatus] = mapped_column(
        Enum(HostingAccountStatus, name="hosting_account_status"),
        nullable=False,
        default=HostingAccountStatus.active,
        server_default=HostingAccountStatus.active.value,
    )

    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # --- Relations ---
    client: Mapped["Client"] = relationship(  # noqa: F821
        "Client", back_populates="hosting_accounts"
    )
    domains: Mapped[list["Domain"]] = relationship(  # noqa: F821
        "Domain", back_populates="hosting_account", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<HostingAccount id={self.id} provider={self.provider} "
            f"client_id={self.client_id}>"
        )
