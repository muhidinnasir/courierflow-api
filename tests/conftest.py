"""Shared pytest fixtures using an isolated database per test."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.cache import get_tracking_cache
from app.core.config import Settings, get_settings
from app.core.metrics import get_metrics
from app.core.rate_limit import get_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import User, UserRole
from app.db.session import build_engine, get_db
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    env_db = os.environ.get("DATABASE_URL")
    database_url = (
        env_db
        if env_db and env_db.startswith("postgresql")
        else f"sqlite:///{tmp_path / 'test.db'}"
    )
    return Settings(
        app_env="test",
        debug=False,
        database_url=database_url,
        jwt_secret_key="test-secret-key-for-automated-suite-minimum-32-bytes",
        access_token_expire_minutes=15,
        refresh_token_expire_days=7,
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    engine = build_engine(test_settings.database_url)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(test_settings: Settings, db_session: Session) -> Generator[TestClient, None, None]:
    get_tracking_cache().clear()
    get_rate_limiter().reset()
    get_metrics().reset()
    app = create_app(test_settings)

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_settings() -> Settings:
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as test_client:
        yield test_client


def create_user(
    db_session: Session,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    password: str = "StrongPass123!",
) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def auth_headers(
    client: TestClient, email: str, password: str = "StrongPass123!"
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# Keep import referenced for strict static checks.
_ = create_engine
