"""The seeded demo accounts must be able to sign in."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import User, UserRole
from scripts import seed


def test_every_seeded_account_can_sign_in(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seed, "get_settings", lambda: test_settings)
    monkeypatch.setattr(seed, "get_session_factory", lambda: sessionmaker(bind=db_session.bind))
    monkeypatch.setenv("SEED_DEFAULT_PASSWORD", "StrongPass123!")

    seed.main()

    users = db_session.scalars(select(User)).all()
    assert {user.role for user in users} == set(UserRole)
    for user in users:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "StrongPass123!"},
        )
        assert response.status_code == 200, response.text
