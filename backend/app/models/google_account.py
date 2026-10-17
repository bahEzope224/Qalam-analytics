"""
Modèle SQLAlchemy – GoogleAccount.

Représente une connexion OAuth à un compte Google appartenant à un client,
utilisée pour accéder aux données GA4 des sites de ce client
(cahier des charges technique V4, section 2 — flux OAuth).

Les tokens sont stockés chiffrés via app.core.crypto (Fernet) — jamais en clair.
"""

from datetime import datetime

from sqlalchemy import String, DateTime, Boolean, func, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base


class GoogleAccount(Base):
    """
    Table `google_accounts` – Comptes Google connectés par client (OAuth GA4).

    Columns:
        id                       : Clé primaire.
        client_id                : Client propriétaire du compte connecté.
        google_email              : Email du compte Google connecté (affichage).
        access_token_encrypted   : Access token OAuth, chiffré (Fernet).
        refresh_token_encrypted  : Refresh token OAuth, chiffré (Fernet).
        scopes                    : Scopes OAuth accordés (GA4 lecture seule).
        is_active                 : Connexion active ou révoquée.
        connected_at              : Date de première connexion.
        last_refreshed_at         : Dernier rafraîchissement de l'access token.

    Relationships:
        client  : Client propriétaire (N→1).
        sites   : Sites autorisés via ce compte (1→N).

    Sécurité :
        access_token_encrypted et refresh_token_encrypted ne doivent JAMAIS
        être exposés tels quels dans les schémas Pydantic de sortie, ni logués.
        Déchiffrer uniquement côté service (app.services.ga4_client), au
        moment de l'appel à l'API GA4 — voir app.core.crypto.decrypt_value().
    """

    __tablename__ = "google_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    client_id: Mapped[int] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True
    )

    google_email: Mapped[str] = mapped_column(String(255), nullable=False)

    access_token_encrypted: Mapped[str] = mapped_column(String(1024), nullable=False)
    refresh_token_encrypted: Mapped[str] = mapped_column(String(1024), nullable=False)
    scopes: Mapped[str] = mapped_column(String(512), nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    connected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # --- Relations ---
    client: Mapped["Client"] = relationship(  # noqa: F821
        "Client", back_populates="google_accounts"
    )
    sites: Mapped[list["Site"]] = relationship(  # noqa: F821
        "Site", back_populates="google_account"
    )

    def __repr__(self) -> str:
        return (
            f"<GoogleAccount id={self.id} client_id={self.client_id} "
            f"email={self.google_email!r}>"
        )
