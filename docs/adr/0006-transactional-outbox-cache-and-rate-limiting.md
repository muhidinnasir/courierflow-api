# ADR 0006: Transactional Outbox, TTL Tracking Cache, and Sliding-Window Rate Limiting

- **Status:** Accepted
- **Date:** 2026-12-29

## Context

As CourierFlow grows toward multi-instance deployment and higher public tracking traffic, three operational risks emerge:
1. Dual writes between PostgreSQL and an external message broker (Kafka/SQS/RabbitMQ) can drop or duplicate domain events on crash.
2. Public `GET /api/v1/tracking/{tracking_number}` absorbs most read traffic and benefits from short-TTL caching with immediate invalidation on status changes.
3. Unauthenticated `/auth/*` and `/tracking/*` routes need basic protection against bursts and credential stuffing.

## Decision

1. **Transactional Outbox (`outbox_events`):** Persist `shipment.created`, `shipment.assigned`, and `shipment.transitioned` inside the same database transaction as the shipment mutation. A separate idempotent worker (`scripts/process_outbox.py`) publishes rows where `published_at IS NULL`.
2. **TTL Tracking Cache (`CacheBackend` protocol):** Cache public non-PII tracking responses (`tracking_cache_ttl_seconds = 30`) and explicitly evict on courier assignment and status transition, exposing `X-Cache: HIT|MISS`.
3. **Sliding-Window Rate Limiter:** Enforce per-IP per-minute limits on `/auth/register`, `/auth/login`, and `/tracking/{tracking_number}`, returning `429 Too Many Requests` with `retry_after_seconds`.
4. **Prometheus Metrics (`GET /metrics`):** Expose request counts, latency sums, cache hits/misses, and the live `courierflow_outbox_pending_events` gauge using zero external runtime dependencies.

## Trade-offs

- **Gain:** Zero lost domain events, fast local/CI setup without requiring Redis or a broker, transparent observability out of the box.
- **Cost:** In-memory cache and rate-limit stores are per-process. Running multiple ECS/Kubernetes replicas requires swapping in a Redis-backed implementation of the same interface.
