"""Tool-calling RAG dispatch assistant service."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Shipment
from app.domain.ai_provider import LLMProvider, LocalGroundedProvider, ToolExecution
from app.domain.dispatch_advisor import DispatchAdvisor, RuleBasedDispatchAdvisor
from app.domain.knowledge_base import HybridKnowledgeRetriever, build_default_retriever
from app.services.shipment_service import build_shipment_snapshot

_TRACKING_RE = re.compile(r"\bCF-\d{6}-[A-F0-9]{8}\b", re.IGNORECASE)


@dataclass(frozen=True)
class CitationItem:
    citation: str
    title: str
    section: str
    score: float


@dataclass(frozen=True)
class AssistantResponseData:
    answer: str
    citations: list[CitationItem]
    tool_calls: list[ToolExecution]
    engine: str
    abstained: bool


def _extract_tracking_number(text: str) -> str | None:
    match = _TRACKING_RE.search(text)
    return match.group(0).upper() if match else None


def ask_dispatch_assistant(
    db: Session,
    *,
    question: str,
    shipment_id: str | None = None,
    top_k: int = 3,
    retriever: HybridKnowledgeRetriever | None = None,
    provider: LLMProvider | None = None,
    advisor: DispatchAdvisor | None = None,
) -> AssistantResponseData:
    active_retriever = retriever or build_default_retriever()
    active_provider = provider or LocalGroundedProvider()
    active_advisor = advisor or RuleBasedDispatchAdvisor()

    tool_calls: list[ToolExecution] = []

    tracking_number = _extract_tracking_number(question)
    shipment: Shipment | None = None
    if shipment_id:
        shipment = db.scalar(
            select(Shipment)
            .options(selectinload(Shipment.events))
            .where(Shipment.id == shipment_id)
        )
    elif tracking_number:
        shipment = db.scalar(
            select(Shipment)
            .options(selectinload(Shipment.events))
            .where(Shipment.tracking_number == tracking_number)
        )

    if shipment is not None:
        tool_calls.append(
            ToolExecution(
                tool="get_shipment_status",
                arguments={"tracking_number": shipment.tracking_number},
                result={
                    "tracking_number": shipment.tracking_number,
                    "status": shipment.status.value,
                    "origin_city": shipment.origin_city,
                    "destination_city": shipment.destination_city,
                    "priority": shipment.priority,
                },
            )
        )
        triage = active_advisor.evaluate(build_shipment_snapshot(shipment))
        tool_calls.append(
            ToolExecution(
                tool="evaluate_shipment_risk",
                arguments={"shipment_id": shipment.id},
                result=asdict(triage),
            )
        )

    retrieved = active_retriever.search(question, top_k=top_k)
    citations = [
        CitationItem(
            citation=item.chunk.citation,
            title=item.chunk.title,
            section=item.chunk.section,
            score=item.score,
        )
        for item in retrieved
    ]

    synthesized = active_provider.synthesize(
        question=question,
        chunks=retrieved,
        tool_results=tool_calls,
    )
    return AssistantResponseData(
        answer=synthesized.answer,
        citations=citations,
        tool_calls=tool_calls,
        engine=synthesized.engine,
        abstained=synthesized.abstained,
    )


def format_sse_event(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


def stream_assistant_events(result: AssistantResponseData) -> Iterator[str]:
    """Yield Server-Sent Events for tool calls, citations, answer tokens, and completion."""
    for call in result.tool_calls:
        yield format_sse_event(
            "tool_call",
            {"tool": call.tool, "arguments": call.arguments, "result": call.result},
        )
    for item in result.citations:
        yield format_sse_event("citation", asdict(item))

    words = result.answer.split(" ")
    for idx, word in enumerate(words):
        chunk = word if idx == 0 else f" {word}"
        yield format_sse_event("token", {"text": chunk})

    yield format_sse_event(
        "done",
        {"engine": result.engine, "abstained": result.abstained},
    )
