"""
Modèle SQLAlchemy – Client.

Représente un client de l'agence QALAM SOFTWARE dans le cadre du pivot
multi-clients de Qalam Analytics (cahier des charges technique V4).
Un client possède plusieurs sites, et peut connecter ses propres comptes
Google (GA4) et comptes d'hébergement (GoDaddy, Hostinger).
"""

from datetime import datetime

from sqlalchemy import String, DateTime, func, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class Client(Base):
    """
    Table `clients` – Clients gérés par l'agence.

    Columns:
        id             : Clé primaire auto-incrémentée.
        name           : Nom du client / de l'entreprise cliente.
        contact_email  : Email de contact principal (optionnel).
        created_at     : Horodatage de création.
        updated_at     : Horodatage de la dernière modification.

    Relationships:
        sites             : Sites web appartenant au client (1→N).
        google_accounts   : Comptes Google connectés pour ce client (1→N).
        hosting_accounts  : Comptes d'hébergement connectés (1→N).

    Note :
        La suppression d'un client ne supprime PAS ses sites en cascade
        (historique de métriques à préserver) — seuls les comptes connectés
        (google_accounts, hosting_accounts) sont supprimés en cascade, car
        ils n'ont pas de valeur en dehors du client auquel ils appartiennent.
    """

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # --- Relations ---
    sites: Mapped[list["Site"]] = relationship(  # noqa: F821
        "Site", back_populates="client"
    )
    google_accounts: Mapped[list["GoogleAccount"]] = relationship(  # noqa: F821
        "GoogleAccount", back_populates="client", cascade="all, delete-orphan"
    )
    hosting_accounts: Mapped[list["HostingAccount"]] = relationship(  # noqa: F821
        "HostingAccount", back_populates="client", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Client id={self.id} name={self.name!r}>"
