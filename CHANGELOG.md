# Changelog

## Unreleased

### Added

- `GET /api/v1/couriers` lists couriers for dispatchers and admins, so a client can offer a choice when assigning

### Fixed

- Seeded demo accounts can sign in. They now use `@courierflow.example`; login rejects the old `@courierflow.local` addresses as a reserved domain. Run `python -m scripts.seed` again to add them to an existing database
- `/assign` and `/transitions` include the event they just recorded in their response
- Timestamps in responses always carry a UTC offset. On SQLite, those read back from the database had none
- `/transitions` no longer marks a shipment `assigned` without a courier. It returns `422 COURIER_REQUIRED`; use `/assign`

## 1.0.0

### Added

- Transactional outbox (`outbox_events` table, migration `0002_outbox_events`) written atomically for `shipment.created`, `shipment.assigned`, and `shipment.transitioned`, with an idempotent relay worker at `scripts/process_outbox.py`
- TTL tracking cache (`app/core/cache.py`, `X-Cache: HIT|MISS`) invalidated automatically on courier assignment and status transitions
- Sliding-window rate limiter (`app/core/rate_limit.py`) on `/api/v1/auth/register`, `/api/v1/auth/login`, and `/api/v1/tracking/{tracking_number}` returning `429` with `retry_after_seconds`
- Prometheus-compatible `/metrics` endpoint exposing HTTP counters, duration sums, cache hits/misses, and the `courierflow_outbox_pending_events` gauge
- Optional `OpenAICompatibleProvider` adapter behind `LLMProvider` (activated via `LLM_PROVIDER=openai_compatible`)
- Fact-coverage assertions in `scripts/eval_assistant.py`
- Local in-process profiler (`scripts/benchmark_local.py`), `loadtest/k6-tracking.js`, and operations runbook (`docs/runbook.md`)
- Expanded AWS Terraform blueprint (`infra/terraform/` — ECR, ECS cluster, Secrets Manager placeholder, CloudWatch CPU alarm, AWS Budgets monthly alert)
- CI jobs for `docker build` and `terraform fmt -check` / `terraform validate`, plus RAG eval gating
- ADR 0006 on outbox events, caching, and rate limiting

### Fixed

- Removed the 320-character excerpt truncation in `LocalGroundedProvider` by selecting relevant lines within a 1,200-character budget so long procedures keep their answer facts intact
- `create_app(settings)` now overrides `Depends(get_settings)` when custom settings are passed explicitly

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
