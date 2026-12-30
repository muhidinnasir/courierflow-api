"""End-to-end shipment workflow, RBAC, and audit trail tests."""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import UserRole
from tests.conftest import auth_headers, create_user


def _sample_shipment() -> dict:
    return {
        "origin_city": "Addis Ababa",
        "destination_city": "Adama",
        "recipient_name": "Dawit Bekele",
        "recipient_phone": "+251911000111",
        "package_weight_kg": 4.5,
        "declared_value_usd": 120.0,
        "priority": "express",
        "notes": "Fragile electronics box",
    }


def test_full_shipment_lifecycle_and_audit_log(client: TestClient, db_session: Session) -> None:
    create_user(db_session, email="cust@ex.com", full_name="Cust", role=UserRole.CUSTOMER)
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    courier = create_user(db_session, email="cour@ex.com", full_name="Cour", role=UserRole.COURIER)

    cust_h = auth_headers(client, "cust@ex.com")
    disp_h = auth_headers(client, "disp@ex.com")
    cour_h = auth_headers(client, "cour@ex.com")

    created = client.post("/api/v1/shipments", json=_sample_shipment(), headers=cust_h)
    assert created.status_code == 201, created.text
    shipment_id = created.json()["id"]

    # Courier cannot assign or access unassigned shipment.
    assert (
        client.post(
            f"/api/v1/shipments/{shipment_id}/assign",
            json={"courier_id": courier.id},
            headers=cour_h,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/shipments/{shipment_id}", headers=cour_h).status_code == 403

    assigned = client.post(
        f"/api/v1/shipments/{shipment_id}/assign",
        json={"courier_id": courier.id},
        headers=disp_h,
    )
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "assigned"

    # Invalid jump straight from assigned -> delivered is rejected.
    bad_jump = client.post(
        f"/api/v1/shipments/{shipment_id}/transitions",
        json={"status": "delivered"},
        headers=cour_h,
    )
    assert bad_jump.status_code == 409
    assert bad_jump.json()["error"]["code"] == "INVALID_TRANSITION"

    for next_status, hub in (
        ("picked_up", "Addis Ababa"),
        ("in_transit", "Modjo"),
        ("failed_delivery", "Adama"),
        ("in_transit", "Adama"),
        ("delivered", "Adama"),
    ):
        res = client.post(
            f"/api/v1/shipments/{shipment_id}/transitions",
            json={"status": next_status, "hub_city": hub},
            headers=cour_h,
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == next_status

    detail = client.get(f"/api/v1/shipments/{shipment_id}", headers=cust_h)
    assert detail.status_code == 200
    assert detail.json()["delivered_at"] is not None
    assert len(detail.json()["events"]) == 7  # created + assigned + 5 transitions


def test_customer_cannot_view_other_customers_shipment(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="a@ex.com", full_name="A", role=UserRole.CUSTOMER)
    create_user(db_session, email="b@ex.com", full_name="B", role=UserRole.CUSTOMER)
    h_a = auth_headers(client, "a@ex.com")
    h_b = auth_headers(client, "b@ex.com")

    created = client.post("/api/v1/shipments", json=_sample_shipment(), headers=h_a)
    shipment_id = created.json()["id"]

    assert client.get(f"/api/v1/shipments/{shipment_id}", headers=h_b).status_code == 403
    assert client.get("/api/v1/shipments", headers=h_b).json()["total"] == 0


def test_assign_and_transition_return_the_event_they_record(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    courier = create_user(db_session, email="cour@ex.com", full_name="Cour", role=UserRole.COURIER)
    headers = auth_headers(client, "disp@ex.com")
    created = client.post("/api/v1/shipments", json=_sample_shipment(), headers=headers)
    url = f"/api/v1/shipments/{created.json()['id']}"

    assigned = client.post(f"{url}/assign", json={"courier_id": courier.id}, headers=headers)
    assert [e["new_status"] for e in assigned.json()["events"]] == ["created", "assigned"]
    assert assigned.json() == client.get(url, headers=headers).json()

    picked_up = client.post(f"{url}/transitions", json={"status": "picked_up"}, headers=headers)
    assert [e["new_status"] for e in picked_up.json()["events"]] == [
        "created",
        "assigned",
        "picked_up",
    ]
    assert picked_up.json() == client.get(url, headers=headers).json()


def test_timestamps_read_back_from_the_database_are_utc(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="cust@ex.com", full_name="Cust", role=UserRole.CUSTOMER)
    headers = auth_headers(client, "cust@ex.com")
    created = client.post("/api/v1/shipments", json=_sample_shipment(), headers=headers).json()
    db_session.expire_all()

    shipment = client.get(f"/api/v1/shipments/{created['id']}", headers=headers).json()
    tracking = client.get(f"/api/v1/tracking/{created['tracking_number']}").json()

    for value in (
        shipment["created_at"],
        shipment["updated_at"],
        shipment["sla_due_at"],
        shipment["events"][0]["created_at"],
        tracking["milestones"][0]["occurred_at"],
    ):
        assert datetime.fromisoformat(value).utcoffset() == timedelta(0), value
    assert shipment["sla_due_at"] == created["sla_due_at"]


def test_transition_cannot_mark_a_shipment_assigned_without_a_courier(
    client: TestClient, db_session: Session
) -> None:
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    headers = auth_headers(client, "disp@ex.com")
    created = client.post("/api/v1/shipments", json=_sample_shipment(), headers=headers)
    url = f"/api/v1/shipments/{created.json()['id']}"

    response = client.post(f"{url}/transitions", json={"status": "assigned"}, headers=headers)

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "COURIER_REQUIRED"
    shipment = client.get(url, headers=headers).json()
    assert (shipment["status"], shipment["version"]) == ("created", 1)
