"""Deterministic RAG evaluation harness for the CourierFlow dispatch assistant.

Measures:
- Retrieval hit rate@3 on in-scope SOP policy questions
- Citation grounding rate (every in-scope answer includes a [source: ...] citation)
- Out-of-scope abstention rate (no fabricated answers on unrelated queries)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from app.domain.ai_provider import LocalGroundedProvider
from app.domain.knowledge_base import build_default_retriever


@dataclass(frozen=True)
class EvalCase:
    question: str
    expected_doc: str | None  # None indicates an out-of-scope query


EVAL_CASES: list[EvalCase] = [
    EvalCase(
        question="What should a dispatcher do when an SLA deadline is breached?",
        expected_doc="sla_escalation",
    ),
    EvalCase(
        question="How long is the SLA for express shipments?",
        expected_doc="sla_escalation",
    ),
    EvalCase(
        question="What happens after two consecutive failed delivery attempts?",
        expected_doc="failed_delivery_sop",
    ),
    EvalCase(
        question="Can a courier cancel a shipment directly?",
        expected_doc="failed_delivery_sop",
    ),
    EvalCase(
        question="How quickly should express unassigned shipments be assigned to a courier?",
        expected_doc="courier_assignment_sop",
    ),
    EvalCase(
        question="What is the handling policy for high-value parcels over USD 500?",
        expected_doc="high_value_fragile_sop",
    ),
    EvalCase(
        question="What is the best pancake recipe with blueberries?",
        expected_doc=None,
    ),
    EvalCase(
        question="Who won the 1998 basketball championship finals?",
        expected_doc=None,
    ),
]


def run_eval() -> dict[str, float]:
    retriever = build_default_retriever()
    provider = LocalGroundedProvider()

    in_scope = [case for case in EVAL_CASES if case.expected_doc is not None]
    out_of_scope = [case for case in EVAL_CASES if case.expected_doc is None]

    hits = 0
    grounded = 0
    for case in in_scope:
        results = retriever.search(case.question, top_k=3)
        matched_docs = {item.chunk.doc_id for item in results}
        if case.expected_doc in matched_docs:
            hits += 1
        answer = provider.synthesize(question=case.question, chunks=results, tool_results=[])
        if not answer.abstained and "[source:" in answer.answer:
            grounded += 1

    abstained = 0
    for case in out_of_scope:
        results = retriever.search(case.question, top_k=3)
        answer = provider.synthesize(question=case.question, chunks=results, tool_results=[])
        if answer.abstained:
            abstained += 1

    hit_rate = hits / len(in_scope)
    grounding_rate = grounded / len(in_scope)
    abstention_rate = abstained / len(out_of_scope)
    return {
        "hit_rate_at_3": round(hit_rate, 3),
        "citation_grounding_rate": round(grounding_rate, 3),
        "out_of_scope_abstention_rate": round(abstention_rate, 3),
    }


def main() -> None:
    metrics = run_eval()
    print("=== CourierFlow RAG Eval ===")
    for name, value in metrics.items():
        print(f"  {name:30s}: {value:.1%}")
    if (
        metrics["hit_rate_at_3"] < 1.0
        or metrics["citation_grounding_rate"] < 1.0
        or metrics["out_of_scope_abstention_rate"] < 1.0
    ):
        print("Eval threshold not met.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
