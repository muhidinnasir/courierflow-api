"""Pluggable LLM synthesis layer with grounded local and OpenAI-compatible adapters."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from app.domain.knowledge_base import RetrievedChunk, tokenize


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


def _select_relevant_excerpt(question: str, content: str, max_chars: int = 1200) -> str:
    """Return full concise sections, or best-matching lines without dropping key facts."""
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    joined = " ".join(lines)
    if len(joined) <= max_chars:
        return joined

    query_terms = set(tokenize(question))
    scored = []
    for idx, line in enumerate(lines):
        line_terms = set(tokenize(line))
        overlap = len(query_terms & line_terms)
        scored.append((overlap, idx, line))

    # Keep matching lines in original document order while respecting max_chars.
    selected_indices = {idx for overlap, idx, _ in scored if overlap > 0}
    if not selected_indices:
        return joined[:max_chars].rstrip() + "..."

    chosen: list[str] = []
    total = 0
    for idx, line in enumerate(lines):
        if idx not in selected_indices:
            continue
        added_len = len(line) + (1 if chosen else 0)
        if total + added_len > max_chars and chosen:
            break
        chosen.append(line)
        total += added_len
    return " ".join(chosen)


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
            excerpt = _select_relevant_excerpt(question, retrieved.chunk.content)
            parts.append(f"{excerpt} [source: {retrieved.chunk.citation}]")

        return GroundedAnswer(
            answer="\n\n".join(parts),
            engine=self.engine_name,
            abstained=False,
        )


class OpenAICompatibleProvider:
    """Optional adapter for Ollama, vLLM, or OpenAI-compatible chat-completions APIs.

    Only activated when LLM_PROVIDER=openai_compatible with base URL and model set.
    Uses Python stdlib urllib so no extra mandatory runtime dependency is required.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.engine_name = f"openai-compatible:{model}"

    def synthesize(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        tool_results: list[ToolExecution],
    ) -> GroundedAnswer:
        if not chunks and not tool_results:
            return GroundedAnswer(
                answer=(
                    "I do not have enough information in the CourierFlow SOP knowledge base "
                    "or shipment records to answer that question safely."
                ),
                engine=self.engine_name,
                abstained=True,
            )

        context_lines: list[str] = []
        for tool_run in tool_results:
            context_lines.append(f"[TOOL {tool_run.tool}] {json.dumps(tool_run.result)}")
        for item in chunks:
            context_lines.append(f"[SOURCE {item.chunk.citation}] {item.chunk.content}")

        payload = {
            "model": self.model,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Answer dispatcher questions using only the provided context. "
                        "Always include [source: <citation>] markers for every policy claim. "
                        "If the context does not answer the question, refuse concisely."
                    ),
                },
                {
                    "role": "user",
                    "content": "Context:\n"
                    + "\n\n".join(context_lines)
                    + f"\n\nQuestion: {question}",
                },
            ],
        }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"LLM provider request failed: {exc}") from exc

        answer = data["choices"][0]["message"]["content"].strip()
        return GroundedAnswer(answer=answer, engine=self.engine_name, abstained=False)
