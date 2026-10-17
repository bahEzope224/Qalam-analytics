"""Refus des réglages dangereux avant que l'application serve une requête."""
import os
from pathlib import Path
import subprocess
import sys

import pytest
from jose import jwt
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import create_refresh_token


def production_config(**overrides):
    values = dict(
        ENV="production", AUTH_ENABLED=True,
        SECRET_KEY="test-only-production-configuration-key",
        ALLOWED_HOSTS=["api.example.com"],
        ALLOWED_ORIGINS=["https://app.example.com"],
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize("overrides", [
    {"AUTH_ENABLED": False},
    {"SECRET_KEY": "changeme-in-production-use-a-long-random-string"},
    {"SECRET_KEY": "short"},
    {"ALGORITHM": "none"},
    {"ALGORITHM": "RS256"},
    {"ACCESS_TOKEN_EXPIRE_MINUTES": 0},
    {"ACCESS_TOKEN_EXPIRE_MINUTES": -1},
    {"REFRESH_TOKEN_EXPIRE_DAYS": 0},
    {"REFRESH_TOKEN_EXPIRE_DAYS": -1},
    {"ALLOWED_HOSTS": []},
    {"ALLOWED_HOSTS": ["*"]},
    {"ALLOWED_HOSTS": ["api.example.com", "*"]},
    {"ALLOWED_HOSTS": ["*.example.com"]},
    {"ALLOWED_HOSTS": [""]},
    {"ALLOWED_HOSTS": ["https://api.example.com"]},
    {"ALLOWED_ORIGINS": ["*"]},
    {"ALLOWED_ORIGINS": ["http://app.example.com"]},
    {"ALLOWED_ORIGINS": ["https://*.example.com"]},
    {"ALLOWED_ORIGINS": ["https://app.example.com/login"]},
    {"ALLOWED_ORIGINS": ["https://app.example.com?token=private"]},
    {"ALLOWED_ORIGINS": ["https://app.example.com#fragment"]},
    {"ALLOWED_ORIGINS": ["https://user:private@app.example.com"]},
    {"ENV": "prodution"},
])
def test_unsafe_production_config_is_rejected(overrides):
    with pytest.raises(ValidationError) as error:
        production_config(**overrides)
    assert "input_value" not in str(error.value)
    assert "test-only-production-configuration-key" not in str(error.value)


@pytest.mark.parametrize("algorithm", ["HS256", "HS384", "HS512"])
def test_explicit_production_configuration_is_accepted(algorithm):
    config = production_config(ALGORITHM=algorithm)
    assert config.AUTH_ENABLED is True
    assert config.ALLOWED_HOSTS == ["api.example.com"]


def test_production_can_disable_cross_origin_access():
    assert production_config(ALLOWED_ORIGINS=[]).ALLOWED_ORIGINS == []


def test_development_keeps_local_origins():
    config = Settings(_env_file=None, SECRET_KEY="test-only-development-key-with-32-characters")
    assert config.ENV != "production"
    assert "http://localhost:5173" in config.ALLOWED_ORIGINS


def test_refresh_token_lifetime_follows_configuration(monkeypatch):
    monkeypatch.setattr(settings, "REFRESH_TOKEN_EXPIRE_DAYS", 2)
    token = create_refresh_token({"sub": "admin@example.com"})
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    assert payload["exp"] - payload["iat"] == 2 * 24 * 60 * 60


def test_application_import_fails_with_unsafe_production_settings(tmp_path):
    env = os.environ.copy()
    env.update(
        ENV="production", AUTH_ENABLED="false",
        SECRET_KEY="test-only-production-configuration-key",
        PYTHONPATH=str(Path(__file__).resolve().parents[1]),
    )
    result = subprocess.run([sys.executable, "-c", "import app.main"],
                            cwd=tmp_path, env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "AUTH_ENABLED" in result.stderr
    assert env["SECRET_KEY"] not in result.stderr
