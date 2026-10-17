"""
Shared pytest fixtures for the backend test suite.

Usage:
    - async tests: use @pytest.mark.asyncio and the `async_client` fixture.
    - sync tests: use the `client` fixture (httpx.TestClient).
"""



import os

# Isoler les imports de tests des secrets et des options du .env local.
# Les tests HTTP substituent la session ; aucune connexion réelle n'est ouverte.
os.environ["ENV"] = "testing"
os.environ["AUTH_ENABLED"] = "true"
os.environ["SECRET_KEY"] = "test-only-key-for-isolated-tests-32-characters"
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/qalam_test")
