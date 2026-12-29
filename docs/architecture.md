# Architecture — CourierFlow API

## System Context (C4 Level 1)

```mermaid
flowchart LR
    Customer["Customer<br/>(Web / Mobile App)"] --> API["CourierFlow API<br/>(FastAPI)"]
    Courier["Courier<br/>(Mobile App)"] --> API
    Dispatcher["Dispatcher / Admin<br/>(Operations Console)"] --> API
    Public["Recipient<br/>(Public Tracking Link)"] --> API

    API --> DB[("PostgreSQL 16<br/>(SQLite in local dev)")]
    API --> Redis[("Redis 7<br/>(Roadmap: cache & rate limits)")]
    API --> Advisor["DispatchAdvisor Port<br/>(rule-based SLA triage)"]
    API --> Assistant["Dispatch Assistant<br/>(procedure search, tools, citations)"]
    Assistant --> Advisor
```

## Container & Module Boundaries (C4 Level 2 / Modular Monolith)

```mermaid
flowchart TB
    subgraph API_Process["courierflow-api (FastAPI, Python 3.12+)"]
        MW["Middleware & Error Envelope<br/>X-Request-ID, Security Headers, JSON Logs"]
        Routers["API v1 Routers<br/>auth · shipments · tracking · analytics · assistant · health"]
        Deps["Auth & RBAC Dependencies<br/>JWT Verification · Role Guards"]
        Services["Application Services<br/>auth · shipment · idempotency"]
        Domain["Pure Domain Layer<br/>Shipment State Machine · DispatchAdvisor Protocol"]
        ORM["SQLAlchemy 2.0 ORM & Alembic Migrations"]
    end

    MW --> Routers
    Routers --> Deps
    Routers --> Services
    Services --> Domain
    Services --> ORM
```

## Shipment State Machine

```mermaid
stateDiagram-v2
    [*] --> created: Customer / Dispatcher creates
    created --> assigned: Dispatcher / Admin assigns courier
    created --> cancelled: Customer / Dispatcher cancels
    assigned --> picked_up: Courier / Dispatcher
    assigned --> cancelled: Customer / Dispatcher cancels
    picked_up --> in_transit: Courier / Dispatcher
    in_transit --> delivered: Courier / Dispatcher
    in_transit --> failed_delivery: Courier / Dispatcher
    failed_delivery --> in_transit: Retry delivery
    failed_delivery --> cancelled: Dispatcher / Admin
    delivered --> [*]
    cancelled --> [*]
```

## Data Model Highlights

| Table | Purpose | Key Constraints / Indexes |
| --- | --- | --- |
| `users` | Accounts with RBAC role (`customer`, `courier`, `dispatcher`, `admin`) | Unique index on lowercased `email` |
| `refresh_tokens` | Hashed opaque refresh tokens grouped by rotation `family_id` | Unique `token_hash`, index on `family_id` |
| `shipments` | Core dispatch aggregate with SLA deadline & optimistic `version` counter | Unique `tracking_number`, composite indexes `(status, created_at)` and `(assigned_courier_id, status)` |
| `shipment_events` | Append-only audit log for every creation, assignment, and status transition | Composite index `(shipment_id, created_at)` |
| `idempotency_records` | Durable mutation replay store with SHA-256 payload hash | Unique `(user_id, route, key)` |

## Security Controls

- **Argon2id** password hashing (`argon2-cffi`).
- **Short-lived JWT access tokens** (`15 min` default) requiring `sub`, `role`, `jti`, `iss`, `aud`, `iat`, `exp`.
- **Refresh-token rotation with reuse detection:** presenting a revoked/rotated token invalidates the entire `family_id`.
- **Privilege escalation guard:** public `/auth/register` only accepts `customer` or `courier` — `dispatcher` and `admin` cannot be self-assigned.
- **Public tracking privacy:** `GET /api/v1/tracking/{tracking_number}` exposes only status, hubs, and timestamps (no recipient name or phone).
- **Fail-fast config validation:** staging and production refuse weak/default `JWT_SECRET_KEY`, `DEBUG=true`, and SQLite `DATABASE_URL`.
- **Security response headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `X-Request-ID`.

## Failure Modes & Mitigations

| Failure Mode | Current Mitigation | Planned Evolution |
| --- | --- | --- |
| Retried `POST /shipments` on flaky mobile network | `Idempotency-Key` persisted in DB; hash mismatch returns `409` | Periodic TTL pruning worker |
| Stolen refresh token replayed | Family-wide revocation on reuse | Optional IP/user-agent anomaly alerts |
| Out-of-order status update from client | Explicit state machine rejects invalid transitions with `409` | Conditional update on `version` column under high write contention |
| Database unreachable during deploy | `/health/ready` returns `503` while `/health/live` stays `200` | Alerting via CloudWatch alarms (Month 4) |

## Local In-Process Benchmark (`scripts/benchmark_local.py`)

Measured on 2026-12-29 across 200 warm cached `GET /api/v1/tracking/{tracking_number}` requests (in-process `TestClient`, SQLite + in-memory TTL cache — excludes real network RTT and TLS):
- **Mean:** `1.27 ms` · **p50:** `1.24 ms` · **p95:** `1.40 ms` · **p99:** `1.50 ms`

For live HTTP load testing against Docker Compose or staging, run `loadtest/k6-tracking.js` with `k6`.

## Capacity Notes (Back-of-the-Envelope Targets)

Designed for a small-to-medium regional courier operation before splitting services:
- **Target initial workload:** ~10k shipments/day (~0.12 writes/s avg, ~2–5 writes/s peak), ~100k tracking reads/day (~1.2 reads/s avg).
- A single stateless FastAPI container + managed PostgreSQL 16 handles this comfortably; Redis caching on `GET /tracking/{id}` and read replicas are the first horizontal scaling steps when tracking volume grows 50–100x.
