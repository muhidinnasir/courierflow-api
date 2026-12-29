"""Tests for tracking cache invalidation, rate limiting, transactional outbox, and metrics."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import OutboxEvent, UserRole
from scripts.eval_assistant import run_eval
from scripts.process_outbox import process_pending_outbox
from tests.conftest import auth_headers, create_user


def test_rag_eval_includes_answer_fact_coverage() -> None:
    metrics = run_eval()
    assert metrics["hit_rate_at_3"] == 1.0
    assert metrics["citation_grounding_rate"] == 1.0
    assert metrics["answer_fact_coverage"] == 1.0
    assert metrics["out_of_scope_abstention_rate"] == 1.0


def test_tracking_cache_hits_and_invalidates_on_transition(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="cust@ex.com", full_name="Cust", role=UserRole.CUSTOMER)
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    courier = create_user(db_session, email="cour@ex.com", full_name="Cour", role=UserRole.COURIER)

    cust_h = auth_headers(client, "cust@ex.com")
    disp_h = auth_headers(client, "disp@ex.com")

    created = client.post(
        "/api/v1/shipments",
        json={
            "origin_city": "Addis Ababa",
            "destination_city": "Bahir Dar",
            "recipient_name": "Hidden",
            "recipient_phone": "+251911000222",
            "package_weight_kg": 1.5,
            "priority": "express",
        },
        headers=cust_h,
    )
    shipment_id = created.json()["id"]
    tracking = created.json()["tracking_number"]

    first = client.get(f"/api/v1/tracking/{tracking}")
    assert first.status_code == 200
    assert first.headers["x-cache"] == "MISS"
    assert first.json()["status"] == "created"

    second = client.get(f"/api/v1/tracking/{tracking}")
    assert second.status_code == 200
    assert second.headers["x-cache"] == "HIT"

    # Assigning a courier invalidates the cached tracking entry.
    assigned = client.post(
        f"/api/v1/shipments/{shipment_id}/assign",
        json={"courier_id": courier.id},
        headers=disp_h,
    )
    assert assigned.status_code == 200

    third = client.get(f"/api/v1/tracking/{tracking}")
    assert third.status_code == 200
    assert third.headers["x-cache"] == "MISS"
    assert third.json()["status"] == "assigned"


def test_transactional_outbox_records_and_relays_events(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="cust@ex.com", full_name="Cust", role=UserRole.CUSTOMER)
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    courier = create_user(db_session, email="cour@ex.com", full_name="Cour", role=UserRole.COURIER)

    cust_h = auth_headers(client, "cust@ex.com")
    disp_h = auth_headers(client, "disp@ex.com")

    created = client.post(
        "/api/v1/shipments",
        json={
            "origin_city": "Addis Ababa",
            "destination_city": "Hawassa",
            "recipient_name": "Meron",
            "recipient_phone": "+251911444555",
            "package_weight_kg": 3.0,
            "priority": "standard",
        },
        headers=cust_h,
    )
    shipment_id = created.json()["id"]

    client.post(
        f"/api/v1/shipments/{shipment_id}/assign",
        json={"courier_id": courier.id},
        headers=disp_h,
    )

    events = list(
        db_session.scalars(select(OutboxEvent).order_by(OutboxEvent.created_at.asc())).all()
    )
    assert [e.event_type for e in events] == ["shipment.created", "shipment.assigned"]
    assert all(e.published_at is None for e in events)

    metrics_before = client.get("/metrics")
    assert metrics_before.status_code == 200
    assert "courierflow_outbox_pending_events 2" in metrics_before.text

    emitted: list[str] = []
    published = process_pending_outbox(
        db_session, publisher=lambda row: emitted.append(row.event_type)
    )
    assert published == 2
    assert emitted == ["shipment.created", "shipment.assigned"]

    # Second run is idempotent (zero duplicate publishes).
    assert process_pending_outbox(db_session) == 0

    metrics_after = client.get("/metrics")
    assert "courierflow_outbox_pending_events 0" in metrics_after.text


def test_sliding_window_rate_limiter_enforces_limit() -> None:
    limiter = SlidingWindowRateLimiter()
    allowed1, _ = limiter.allow("ip:1", limit=2, window_seconds=60)
    allowed2, _ = limiter.allow("ip:1", limit=2, window_seconds=60)
    allowed3, retry_after = limiter.allow("ip:1", limit=2, window_seconds=60)
    assert allowed1 is True
    assert allowed2 is True
    assert allowed3 is False
    assert retry_after >= 1


def test_tracking_endpoint_returns_429_when_rate_limited(
    client: TestClient,
    test_settings: Settings,
) -> None:
    test_settings.rate_limit_tracking_per_minute = 2
    client.get("/api/v1/tracking/CF-000000-00000001")
    client.get("/api/v1/tracking/CF-000000-00000001")
    blocked = client.get("/api/v1/tracking/CF-000000-00000001")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
