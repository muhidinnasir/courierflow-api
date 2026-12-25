# ADR 0005: Hybrid RAG Retrieval, Grounded Citations, and Deterministic Evals

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

Dispatchers need fast answers combining live shipment state (tracking status, SLA risk) with operational policies (SLA escalation, failed deliveries, high-value parcels). Adding an ungrounded LLM directly would introduce paid API requirements in CI, flaky tests, and hallucination risks.

## Decision

1. Index Markdown SOP documents under `docs/knowledge_base/` by H2 section with a **hybrid retriever** (`HybridKnowledgeRetriever`) combining BM25 lexical scoring (55%) and L2-normalized term + bigram cosine similarity (45%).
2. Keep both embedding (`Embedder`) and synthesis (`LLMProvider`) behind Protocols so `pgvector` and external LLM providers (Anthropic, OpenAI, Ollama) can be plugged in without changing API contracts or business logic.
3. Ship a deterministic `LocalGroundedProvider` (`engine="grounded-rag-v1"`) that cites retrieved sections inline (`[source: doc_id#section]`) and **abstains** (`abstained=True`) when no SOP chunk or shipment tool result clears the relevance threshold.
4. Provide bounded tool execution (`get_shipment_status`, `evaluate_shipment_risk`) scoped to `dispatcher` and `admin` roles, exposed over both JSON (`POST /api/v1/assistant/ask`) and SSE streaming (`POST /api/v1/assistant/ask/stream`).
5. Gate retrieval and grounding quality with `scripts/eval_assistant.py`.

## Trade-offs

- **Gain:** Zero hallucination on out-of-scope questions, full offline CI reproducibility, auditable citations, and clean streaming SSE contract ready for mobile/web clients.
- **Cost:** Sparse local embeddings excel at policy terminology rather than broad paraphrase semantics until a dense embedding model + `pgvector` index is wired in.
