"""Tests ensuring unsafe production settings fail fast at startup."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_default_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://user:pass@localhost:5432/prod",
        )


def test_production_rejects_sqlite() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            database_url="sqlite:///./prod.db",
            jwt_secret_key="a-very-strong-random-production-secret-key-32plus",
        )


def test_production_rejects_debug_true() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=True,
            database_url="postgresql+psycopg://user:pass@localhost:5432/prod",
            jwt_secret_key="a-very-strong-random-production-secret-key-32plus",
        )
