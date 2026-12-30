"""Courier listing: who may read it, what it holds and how it pages."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import UserRole
from tests.conftest import auth_headers, create_user


@pytest.mark.parametrize("role", [UserRole.DISPATCHER, UserRole.ADMIN])
def test_dispatch_roles_can_page_through_couriers_only(
    client: TestClient, db_session: Session, role: UserRole
) -> None:
    create_user(db_session, email="desk@ex.com", full_name="Abel", role=role)
    create_user(db_session, email="cust@ex.com", full_name="Biruk", role=UserRole.CUSTOMER)
    sara = create_user(db_session, email="sara@ex.com", full_name="Sara", role=UserRole.COURIER)
    hana = create_user(db_session, email="hana@ex.com", full_name="Hana", role=UserRole.COURIER)
    headers = auth_headers(client, "desk@ex.com")

    response = client.get("/api/v1/couriers", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [
            {"id": hana.id, "full_name": "Hana", "email": "hana@ex.com"},
            {"id": sara.id, "full_name": "Sara", "email": "sara@ex.com"},
        ],
        "total": 2,
        "limit": 20,
        "offset": 0,
    }

    second = client.get("/api/v1/couriers?limit=1&offset=1", headers=headers).json()
    assert [item["id"] for item in second["items"]] == [sara.id]
    assert second["total"] == 2


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER])
def test_other_roles_cannot_list_couriers(
    client: TestClient, db_session: Session, role: UserRole
) -> None:
    create_user(db_session, email="user@ex.com", full_name="User", role=role)
    headers = auth_headers(client, "user@ex.com")

    assert client.get("/api/v1/couriers", headers=headers).status_code == 403
    assert client.get("/api/v1/couriers").status_code == 401
