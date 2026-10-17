"""OAuth state à usage unique et expiration des tokens Google.

Revision ID: 9c82e7ab103f
Revises: 7a3f9c1d5e2b
"""
from alembic import op
import sqlalchemy as sa

revision = "9c82e7ab103f"
down_revision = "7a3f9c1d5e2b"
branch_labels = None
depends_on = None


def upgrade():
    # NULL pour les anciennes connexions : un refresh sera exigé avant réutilisation.
    op.add_column("google_accounts", sa.Column("token_expires_at", sa.DateTime(timezone=True)))
    op.add_column("google_accounts", sa.Column("last_error", sa.String(64)))
    op.create_table(
        "google_oauth_states",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_google_oauth_states_expires_at", "google_oauth_states", ["expires_at"])


def downgrade():
    op.drop_index("ix_google_oauth_states_expires_at", table_name="google_oauth_states")
    op.drop_table("google_oauth_states")
    op.drop_column("google_accounts", "last_error")
    op.drop_column("google_accounts", "token_expires_at")
