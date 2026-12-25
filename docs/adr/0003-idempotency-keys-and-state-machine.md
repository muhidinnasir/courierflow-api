# ADR 0003: Durable Idempotency Keys and Explicit State Machine

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

Mobile clients retrying `POST /api/v1/shipments` after timeouts can accidentally register duplicate parcels, and concurrent updates can push a shipment into invalid states (e.g., cancelling after pickup).

## Decision

1. Accept an optional `Idempotency-Key` header on shipment creation, persisted atomically alongside the created row in `idempotency_records`, scoped by `(user_id, route, key)`. Matching payloads replay the original response with `X-Idempotent-Replay: true`; different payloads return `409 Conflict`.
2. Enforce all shipment lifecycle changes through a pure domain state machine (`app/domain/state_machine.py`) and role guard matrix, recording every change in an append-only `shipment_events` table.

## Trade-offs

- **Gain:** Safe client retries and guaranteed auditability with no extra broker or cache required.
- **Cost:** `idempotency_records` grows over time and will need a retention cleanup job once deployed at scale.
