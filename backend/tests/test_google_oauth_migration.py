"""La migration conserve les tokens existants à l'aller et au retour."""
import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_oauth_migration_preserves_existing_tokens():
    path = Path(__file__).resolve().parents[1] / "alembic/versions/20261015_1200_9c82e7ab103f_secure_google_oauth.py"
    spec = importlib.util.spec_from_file_location("oauth_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE clients (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE google_accounts (id INTEGER PRIMARY KEY, access_token_encrypted TEXT)"))
        connection.execute(text("INSERT INTO google_accounts VALUES (1, 'existing-encrypted-token')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            assert "google_oauth_states" in inspect(connection).get_table_names()
            row = connection.execute(text("SELECT * FROM google_accounts")).mappings().one()
            assert row["access_token_encrypted"] == "existing-encrypted-token"
            assert row["token_expires_at"] is None and row["last_error"] is None
            migration.downgrade()
            assert "google_oauth_states" not in inspect(connection).get_table_names()
            assert connection.execute(text("SELECT access_token_encrypted FROM google_accounts")).scalar_one() == "existing-encrypted-token"
    engine.dispose()
