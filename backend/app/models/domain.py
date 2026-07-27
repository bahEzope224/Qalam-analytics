"""
Modèle SQLAlchemy – Domain.

Représente un nom de domaine géré via un compte d'hébergement connecté
(GoDaddy ou Hostinger). Lecture seule dans un premier temps — voir MoSCoW
du cahier des charges technique V4 (Should have).
"""

import enum
from datetime import date, datetime

from sqlalchemy import String, Date, DateTime, Enum, func, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class DomainStatus(str, enum.Enum):
    """Statut d'un nom de domaine."""
    active = "active"
    expiring_soon = "expiring_soon"
    expired = "expired"
    unknown = "unknown"


class Domain(Base):
    """
    Table `domains` – Noms de domaine suivis par client, via un hébergeur.

    Columns:
        id                   : Clé primaire.
        hosting_account_id   : Compte d'hébergement gérant ce domaine.
        name                 : Nom de domaine (ex. "certiskool.fr").
        expiration_date      : Date d'expiration connue (optionnelle).
        status               : Statut courant.
        last_synced_at       : Dernière synchronisation avec l'API du fournisseur.
        created_at           : Date d'ajout en base.

    Relationships:
        hosting_account  : Compte d'hébergement associé (N→1).
    """

    __tablename__ = "domains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    hosting_account_id: Mapped[int] = mapped_column(
        ForeignKey("hosting_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    expiration_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    status: Mapped[DomainStatus] = mapped_column(
        Enum(DomainStatus, name="domain_status"),
        nullable=False,
        default=DomainStatus.unknown,
        server_default=DomainStatus.unknown.value,
    )

    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # --- Relations ---
    hosting_account: Mapped["HostingAccount"] = relationship(  # noqa: F821
        "HostingAccount", back_populates="domains"
    )

    def __repr__(self) -> str:
        return f"<Domain id={self.id} name={self.name!r} status={self.status}>"
