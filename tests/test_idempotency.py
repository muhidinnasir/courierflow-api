"""Idempotency replay and conflict protection tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import UserRole
from tests.conftest import auth_headers, create_user


def test_idempotent_shipment_creation_replays_and_detects_conflicts(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="idem@ex.com", full_name="Idem", role=UserRole.CUSTOMER)
    headers = auth_headers(client, "idem@ex.com") | {"Idempotency-Key": "order-abc-123"}
    payload = {
        "origin_city": "Addis Ababa",
        "destination_city": "Hawassa",
        "recipient_name": "Sara Tadesse",
        "recipient_phone": "+251911222333",
        "package_weight_kg": 2.0,
        "priority": "standard",
    }

    first = client.post("/api/v1/shipments", json=payload, headers=headers)
    second = client.post("/api/v1/shipments", json=payload, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.headers["x-idempotent-replay"] == "true"
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["tracking_number"] == second.json()["tracking_number"]

    listing = client.get("/api/v1/shipments", headers=auth_headers(client, "idem@ex.com"))
    assert listing.json()["total"] == 1

    # Reusing the key with a modified payload must fail with 409 Conflict.
    mutated = payload | {"destination_city": "Bahir Dar"}
    conflict = client.post("/api/v1/shipments", json=mutated, headers=headers)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
