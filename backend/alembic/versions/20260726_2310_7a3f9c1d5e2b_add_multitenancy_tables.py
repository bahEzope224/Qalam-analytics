"""add multitenancy tables (clients, google_accounts, hosting_accounts, domains)

Revision ID: 7a3f9c1d5e2b
Revises: 1bb4a7146f0a
Create Date: 2026-07-26 23:10:00.000000+00:00

Pivot multi-clients (cahier des charges technique V4, validé par le tuteur
de stage le 20/07/2026). Introduit :
- `clients`           : les clients de l'agence.
- `google_accounts`   : connexions OAuth Google (GA4) par client.
- `hosting_accounts`  : connexions par token API (GoDaddy, Hostinger) par client.
- `domains`           : noms de domaine suivis via un compte d'hébergement.
- `sites.client_id` et `sites.google_account_id` : rattachement (nullable)
  des sites existants à un client / compte Google.

Nindohost est mis au point mort : aucune colonne ni valeur d'enum créée
pour ce fournisseur (cf. app/models/hosting_account.py).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7a3f9c1d5e2b"
down_revision: Union[str, None] = "1bb4a7146f0a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Crée les tables du pivot multi-clients et étend `sites`."""

    # ------------------------------------------------------------------
    # Table : clients
    # ------------------------------------------------------------------
    op.create_table(
        "clients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clients")),
    )

    # ------------------------------------------------------------------
    # Table : google_accounts
    # ------------------------------------------------------------------
    op.create_table(
        "google_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("google_email", sa.String(length=255), nullable=False),
        sa.Column("access_token_encrypted", sa.String(length=1024), nullable=False),
        sa.Column("refresh_token_encrypted", sa.String(length=1024), nullable=False),
        sa.Column("scopes", sa.String(length=512), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "connected_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["clients.id"],
            name=op.f("fk_google_accounts_client_id_clients"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_google_accounts")),
    )
    op.create_index(
        op.f("ix_google_accounts_client_id"),
        "google_accounts", ["client_id"], unique=False,
    )

    # ------------------------------------------------------------------
    # Table : hosting_accounts
    # ------------------------------------------------------------------
    op.create_table(
        "hosting_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column(
            "provider",
            sa.Enum("godaddy", "hostinger", name="hosting_provider"),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("api_token_encrypted", sa.String(length=1024), nullable=False),
        sa.Column(
            "status",
            sa.Enum("active", "error", "revoked", name="hosting_account_status"),
            server_default="active",
            nullable=False,
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["clients.id"],
            name=op.f("fk_hosting_accounts_client_id_clients"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hosting_accounts")),
    )
    op.create_index(
        op.f("ix_hosting_accounts_client_id"),
        "hosting_accounts", ["client_id"], unique=False,
    )

    # ------------------------------------------------------------------
    # Table : domains
    # ------------------------------------------------------------------
    op.create_table(
        "domains",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("hosting_account_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("expiration_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "active", "expiring_soon", "expired", "unknown", name="domain_status"
            ),
            server_default="unknown",
            nullable=False,
        ),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["hosting_account_id"],
            ["hosting_accounts.id"],
            name=op.f("fk_domains_hosting_account_id_hosting_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_domains")),
        sa.UniqueConstraint("name", name=op.f("uq_domains_name")),
    )
    op.create_index(
        op.f("ix_domains_hosting_account_id"),
        "domains", ["hosting_account_id"], unique=False,
    )

    # ------------------------------------------------------------------
    # Table : sites — rattachement optionnel à un client / compte Google
    # ------------------------------------------------------------------
    op.add_column("sites", sa.Column("client_id", sa.Integer(), nullable=True))
    op.add_column(
        "sites", sa.Column("google_account_id", sa.Integer(), nullable=True)
    )
    op.create_index(op.f("ix_sites_client_id"), "sites", ["client_id"], unique=False)
    op.create_index(
        op.f("ix_sites_google_account_id"), "sites", ["google_account_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_sites_client_id_clients"),
        "sites", "clients", ["client_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_sites_google_account_id_google_accounts"),
        "sites", "google_accounts", ["google_account_id"], ["id"], ondelete="SET NULL",
    )


def downgrade() -> None:
    """Annule le pivot multi-clients (dans l'ordre inverse des FK)."""
    op.drop_constraint(
        op.f("fk_sites_google_account_id_google_accounts"), "sites", type_="foreignkey"
    )
    op.drop_constraint(op.f("fk_sites_client_id_clients"), "sites", type_="foreignkey")
    op.drop_index(op.f("ix_sites_google_account_id"), table_name="sites")
    op.drop_index(op.f("ix_sites_client_id"), table_name="sites")
    op.drop_column("sites", "google_account_id")
    op.drop_column("sites", "client_id")

    op.drop_index(op.f("ix_domains_hosting_account_id"), table_name="domains")
    op.drop_table("domains")
    sa.Enum(name="domain_status").drop(op.get_bind(), checkfirst=True)

    op.drop_index(op.f("ix_hosting_accounts_client_id"), table_name="hosting_accounts")
    op.drop_table("hosting_accounts")
    sa.Enum(name="hosting_account_status").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="hosting_provider").drop(op.get_bind(), checkfirst=True)

    op.drop_index(op.f("ix_google_accounts_client_id"), table_name="google_accounts")
    op.drop_table("google_accounts")

    op.drop_table("clients")
