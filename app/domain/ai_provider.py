"""Pluggable LLM synthesis layer with a deterministic grounded local baseline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.domain.knowledge_base import RetrievedChunk


@dataclass(frozen=True)
class ToolExecution:
    tool: str
    arguments: dict[str, str]
    result: dict[str, object]


@dataclass(frozen=True)
class GroundedAnswer:
    answer: str
    engine: str
    abstained: bool


class LLMProvider(Protocol):
    engine_name: str

    def synthesize(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        tool_results: list[ToolExecution],
    ) -> GroundedAnswer: ...


class LocalGroundedProvider:
    """Deterministic zero-hallucination synthesizer grounded in tools + SOP chunks."""

    engine_name = "grounded-rag-v1"

    def synthesize(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        tool_results: list[ToolExecution],
    ) -> GroundedAnswer:
        _ = question
        if not chunks and not tool_results:
            return GroundedAnswer(
                answer=(
                    "I do not have enough information in the CourierFlow SOP knowledge base "
                    "or shipment records to answer that question safely."
                ),
                engine=self.engine_name,
                abstained=True,
            )

        parts: list[str] = []
        for tool_run in tool_results:
            if tool_run.tool == "get_shipment_status":
                status_val = tool_run.result.get("status", "unknown")
                tracking = tool_run.result.get("tracking_number", "")
                origin = tool_run.result.get("origin_city", "")
                dest = tool_run.result.get("destination_city", "")
                parts.append(
                    f"Shipment {tracking} ({origin} -> {dest}) is currently '{status_val}'."
                )
            elif tool_run.tool == "evaluate_shipment_risk":
                risk = tool_run.result.get("risk_level", "unknown")
                action = tool_run.result.get("recommended_action", "")
                reasons = ", ".join(tool_run.result.get("reason_codes", []))
                parts.append(f"Risk triage: {risk} ({reasons}). Recommended action: {action}")

        for retrieved in chunks:
            first_lines = " ".join(
                line.strip() for line in retrieved.chunk.content.splitlines() if line.strip()
            )
            snippet = first_lines[:320].rstrip()
            if len(first_lines) > 320:
                snippet = f"{snippet}..."
            parts.append(f"{snippet} [source: {retrieved.chunk.citation}]")

        return GroundedAnswer(
            answer="\n\n".join(parts),
            engine=self.engine_name,
            abstained=False,
        )
