"""Public tracking privacy and dispatcher analytics tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import UserRole
from tests.conftest import auth_headers, create_user


def test_public_tracking_omits_pii_and_analytics_restricted(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="cust@ex.com", full_name="Cust", role=UserRole.CUSTOMER)
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    cust_h = auth_headers(client, "cust@ex.com")
    disp_h = auth_headers(client, "disp@ex.com")

    created = client.post(
        "/api/v1/shipments",
        json={
            "origin_city": "Addis Ababa",
            "destination_city": "Dire Dawa",
            "recipient_name": "Private Recipient",
            "recipient_phone": "+251911999888",
            "package_weight_kg": 1.2,
            "priority": "standard",
        },
        headers=cust_h,
    )
    tracking_number = created.json()["tracking_number"]

    tracking = client.get(f"/api/v1/tracking/{tracking_number.lower()}")
    assert tracking.status_code == 200
    body = tracking.json()
    assert body["tracking_number"] == tracking_number
    assert "recipient_name" not in body
    assert "recipient_phone" not in body
    assert len(body["milestones"]) == 1

    # Customers cannot read operational analytics.
    assert client.get("/api/v1/analytics/summary", headers=cust_h).status_code == 403

    summary = client.get("/api/v1/analytics/summary", headers=disp_h)
    assert summary.status_code == 200
    assert summary.json()["total_shipments"] == 1
    assert summary.json()["counts_by_status"]["created"] == 1
