"""Tests for hybrid SOP RAG retrieval, tool-calling assistant, SSE streaming, and evals."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import UserRole
from app.domain.knowledge_base import build_default_retriever
from scripts.eval_assistant import run_eval
from tests.conftest import auth_headers, create_user


def test_hybrid_retriever_matches_expected_sop() -> None:
    retriever = build_default_retriever()
    results = retriever.search("What is the policy for failed delivery attempts?", top_k=2)
    assert results
    assert results[0].chunk.doc_id == "failed_delivery_sop"


def test_rag_eval_harness_passes_thresholds() -> None:
    metrics = run_eval()
    assert metrics["hit_rate_at_3"] == 1.0
    assert metrics["citation_grounding_rate"] == 1.0
    assert metrics["out_of_scope_abstention_rate"] == 1.0


def test_assistant_ask_with_tool_calling_and_citations(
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
            "destination_city": "Adama",
            "recipient_name": "Dawit",
            "recipient_phone": "+251911000111",
            "package_weight_kg": 2.0,
            "priority": "express",
        },
        headers=cust_h,
    )
    tracking = created.json()["tracking_number"]

    # Customers cannot query the internal dispatch assistant.
    assert (
        client.post(
            "/api/v1/assistant/ask",
            json={"question": "How do we handle SLA breaches?"},
            headers=cust_h,
        ).status_code
        == 403
    )

    response = client.post(
        "/api/v1/assistant/ask",
        json={
            "question": f"Check shipment {tracking} and explain the express SLA escalation policy."
        },
        headers=disp_h,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["abstained"] is False
    assert body["engine"] == "grounded-rag-v1"
    assert "[source:" in body["answer"]
    tool_names = [call["tool"] for call in body["tool_calls"]]
    assert tool_names == ["get_shipment_status", "evaluate_shipment_risk"]
    assert body["citations"]


def test_assistant_ask_abstains_on_out_of_scope_query(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    disp_h = auth_headers(client, "disp@ex.com")

    response = client.post(
        "/api/v1/assistant/ask",
        json={"question": "Give me a chocolate cake recipe with strawberries."},
        headers=disp_h,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["abstained"] is True
    assert body["citations"] == []
    assert body["tool_calls"] == []


def test_assistant_ask_stream_emits_sse_events(
    client: TestClient,
    db_session: Session,
) -> None:
    create_user(db_session, email="disp@ex.com", full_name="Disp", role=UserRole.DISPATCHER)
    disp_h = auth_headers(client, "disp@ex.com")

    response = client.post(
        "/api/v1/assistant/ask/stream",
        json={"question": "What is the policy for high-value fragile parcels?"},
        headers=disp_h,
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert "event: citation" in text
    assert "event: token" in text
    assert "event: done" in text
