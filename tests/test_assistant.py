"""Tests for the pluggable rule-based dispatch triage advisor."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import ShipmentStatus, UserRole
from app.domain.dispatch_advisor import RuleBasedDispatchAdvisor, ShipmentSnapshot
from tests.conftest import auth_headers, create_user


def test_advisor_flags_high_risk_on_sla_breach_and_failure() -> None:
    now = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
    advisor = RuleBasedDispatchAdvisor()
    result = advisor.evaluate(
        ShipmentSnapshot(
            tracking_number="CF-261225-ABCD1234",
            status=ShipmentStatus.FAILED_DELIVERY,
            priority="express",
            origin_city="Addis Ababa",
            destination_city="Adama",
            sla_due_at=now - timedelta(hours=2),
            failed_attempts=1,
            has_assigned_courier=True,
        ),
        now=now,
    )
    assert result.risk_level == "high"
    assert "SLA_BREACHED" in result.reason_codes
    assert "CURRENTLY_FAILED_DELIVERY" in result.reason_codes
    assert result.engine == "rule-based-v1"


def test_assistant_endpoint_requires_dispatcher_role(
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
            "destination_city": "Mekelle",
            "recipient_name": "Abel",
            "recipient_phone": "+251911333444",
            "package_weight_kg": 3.0,
            "priority": "express",
        },
        headers=cust_h,
    )
    shipment_id = created.json()["id"]

    assert client.get(f"/api/v1/assistant/triage/{shipment_id}", headers=cust_h).status_code == 403
    res = client.get(f"/api/v1/assistant/triage/{shipment_id}", headers=disp_h)
    assert res.status_code == 200
    assert "UNASSIGNED_SHIPMENT" in res.json()["reason_codes"]
    assert res.json()["engine"] == "rule-based-v1"
