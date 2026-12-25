# Changelog

## 0.2.0

### Added

- Dispatch assistant at `POST /api/v1/assistant/ask`, with a Server-Sent Events version at `/ask/stream`
- Procedure search over `docs/knowledge_base/`, combining BM25 with n-gram similarity
- Source citations on answers, and a clear refusal when nothing relevant is found
- Shipment status and SLA risk lookups inside assistant answers
- `scripts/eval_assistant.py`, a fixed set of eight questions that guards retrieval, citations and refusals
- ADR 0005 on retrieval and evaluation

### Known limits

- No LLM is connected yet. Answers quote the matching procedure sections, cut at 320 characters.

## 0.1.0

- Core dispatch API: accounts, roles, refresh-token rotation, shipments, state machine, idempotency, tracking and analytics
