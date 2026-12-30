# CourierFlow API

[![CI](https://github.com/muhidinnasir/courierflow-api/actions/workflows/ci.yml/badge.svg)](https://github.com/muhidinnasir/courierflow-api/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org)

A clean-room **courier and shipment dispatch backend** built as a public portfolio project to demonstrate backend API design, database migrations, authentication security, explicit domain modeling, automated testing, and container/CI readiness.

> **Scope note:** This is an independent portfolio project written from scratch to expand my public backend/cloud engineering work. It contains no employer or client code, credentials, or proprietary data.

## Architecture

```mermaid
flowchart LR
    Clients["Web / Mobile / Public Tracking"] --> API["FastAPI (Modular Monolith)<br/>RBAC · State Machine · Idempotency"]
    API --> DB[("PostgreSQL 16<br/>(SQLite in local tests)")]
    API --> Redis[("Redis 7<br/>(Compose service, future cache/limits)")]
    API --> Advisor["DispatchAdvisor port<br/>(rule-based SLA triage)"]
    API --> Assistant["Dispatch assistant<br/>(procedure search, tools, citations)"]
    Assistant --> Advisor
```

Full C4 diagrams, state machine, failure modes, and capacity notes live in [`docs/architecture.md`](docs/architecture.md), alongside six Architecture Decision Records in [`docs/adr/`](docs/adr/) and the operational runbook in [`docs/runbook.md`](docs/runbook.md).

## What It Demonstrates

- **Authentication & RBAC:** Argon2id hashing, short-lived JWT access tokens, opaque refresh tokens hashed with SHA-256, rotation with **family-wide reuse detection**, and public signup blocked from privileged roles (`dispatcher`, `admin`).
- **Domain Integrity:** Explicit shipment lifecycle state machine (`created -> assigned -> picked_up -> in_transit -> failed_delivery / delivered / cancelled`) with role-gated transitions and `409 Conflict` responses on invalid moves.
- **Idempotency:** Optional `Idempotency-Key` header on `POST /api/v1/shipments` backed by a durable DB table; identical retries replay the original response with `X-Idempotent-Replay: true`, while modified payloads fail with `409 Conflict`.
- **Auditability & Privacy:** Append-only `shipment_events` log for every change, plus a public non-PII tracking endpoint that strips recipient name and phone.
- **Observability & Fail-Fast Config:** Structured JSON logs with `X-Request-ID`, Prometheus `/metrics` endpoint (HTTP counters, duration sums, cache hits/misses, outbox backlog gauge), security response headers, liveness/readiness probes, and startup validation refusing default secrets or SQLite in `staging`/`production`.
- **Reliability & Scale Readiness:** Transactional outbox (`outbox_events` + idempotent `scripts/process_outbox.py` relay worker), TTL tracking cache (`X-Cache: HIT|MISS`) invalidated on assignment/transition, sliding-window rate limiting (`429` + `retry_after_seconds`) on `/auth/*` and `/tracking/*`, plus `loadtest/k6-tracking.js` and `scripts/benchmark_local.py` ([ADR 0006](docs/adr/0006-transactional-outbox-cache-and-rate-limiting.md)).
- **Dispatch Assistant:** Answers dispatcher questions from [`docs/knowledge_base/`](docs/knowledge_base/) and live shipment tools, cites every source, and declines when nothing relevant is found. Uses relevant-line selection (fixing the v0.2.0 320-character truncation) and ships an optional `OpenAICompatibleProvider` adapter behind `LLMProvider` ([ADR 0005](docs/adr/0005-hybrid-rag-and-grounded-evals.md)).
- **Migrations, Docker, CI & IaC Blueprint:** Alembic migrations tested round-trip (`upgrade -> downgrade -> upgrade`) against PostgreSQL 16, multi-stage non-root `Dockerfile` verified in CI, `docker-compose.yml`, and AWS Terraform blueprint (`infra/terraform/`) validated with `terraform fmt -check` and `terraform validate` in GitHub Actions.

## API Surface

Interactive OpenAPI docs are served at `/docs` and `/redoc` when running locally.

| Method & Path | Access | Purpose |
| --- | --- | --- |
| `GET /health/live`, `GET /health/ready` | Public | Liveness and DB readiness probes |
| `POST /api/v1/auth/register` | Public (`customer` / `courier`) | Create account and issue token pair |
| `POST /api/v1/auth/login` | Public | Authenticate and issue token pair |
| `POST /api/v1/auth/refresh` | Public (refresh token) | Rotate refresh token; revoke family on reuse |
| `POST /api/v1/auth/logout` | Public (refresh token) | Revoke refresh token |
| `GET /api/v1/auth/me` | Authenticated | Return current user profile |
| `GET /api/v1/couriers` | `dispatcher`, `admin` | Paginated courier list, for choosing who to assign |
| `POST /api/v1/shipments` | `customer`, `dispatcher`, `admin` | Register shipment (supports `Idempotency-Key`) |
| `GET /api/v1/shipments` | Authenticated (scoped by role) | Paginated shipment listing with `?status=` filter |
| `GET /api/v1/shipments/{id}` | Owner, assigned courier, `dispatcher`, `admin` | Shipment details + append-only event history |
| `POST /api/v1/shipments/{id}/assign` | `dispatcher`, `admin` | Assign courier and move `created -> assigned` |
| `POST /api/v1/shipments/{id}/transitions` | Role-gated | Apply validated state transition (`assigned` only through `/assign`) |
| `GET /api/v1/tracking/{tracking_number}` | Public | Non-PII milestone timeline |
| `GET /api/v1/analytics/summary` | `dispatcher`, `admin` | Status counts, on-time SLA rate, active workload |
| `GET /api/v1/assistant/triage/{id}` | `dispatcher`, `admin` | SLA risk score & recommended action (`rule-based-v1`) |
| `POST /api/v1/assistant/ask` | `dispatcher`, `admin` | Answer with citations and tool results (JSON) |
| `GET /metrics` | Public | Prometheus-format HTTP, cache, and outbox metrics |
| `POST /api/v1/assistant/ask/stream` | `dispatcher`, `admin` | The same answer as Server-Sent Events |

### Asking the assistant

```bash
curl -N http://127.0.0.1:8000/api/v1/assistant/ask/stream \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question": "What happens after two consecutive failed delivery attempts?"}'
```

```text
event: citation
data: {"citation": "failed_delivery_sop#required-steps", "title": "Standard Operating Procedure: Failed Delivery Handling", "section": "Required Steps", "score": 0.7113}

event: token
data: {"text": "1."}

...

event: done
data: {"engine": "grounded-rag-v1", "abstained": false}
```

The answer is composed in full before it is streamed. The event format is the contract clients can build on now, and it stays the same when an LLM provider produces the tokens.

### How the assistant is checked

`python -m scripts.eval_assistant` runs a small fixed set of questions and fails if any check falls below 100%.

| Check | Questions | Result |
| --- | --- | --- |
| The right procedure is in the top 3 results | 6 | 6 of 6 |
| The answer cites a source | 6 | 6 of 6 |
| Required key policy facts remain in the answer | 6 | 6 of 6 |
| Unrelated questions are declined | 2 | 2 of 2 |

This is a regression check over four short documents, not a broad LLM benchmark. Connect an external model via `LLM_PROVIDER=openai_compatible` (`LLM_API_BASE_URL`, `LLM_MODEL`, optional `LLM_API_KEY`) to synthesize free-form responses.

## Quick Start

### Local (SQLite, zero external services)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

alembic upgrade head
python -m scripts.seed       # prints local demo credentials
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs> to explore the interactive API.

### Docker Compose (PostgreSQL 16 + Redis 7)

```bash
docker compose up --build
```

### Lint & Tests

```bash
make lint
make test
```

GitHub Actions runs `ruff check`, `ruff format --check`, and `pytest` across **Python 3.12 & 3.13 (SQLite)** plus an **Alembic round-trip + full Pytest run against PostgreSQL 16**.

## Roadmap (Building in Public)

| Phase | Deliverable | Status |
| --- | --- | --- |
| 1 | Core dispatch API, auth rotation, state machine, idempotency, Alembic, CI | Complete (`v0.1.0`) |
| 2 | Dispatch assistant: hybrid search, citations, tools, SSE, fact-checked evals, optional LLM adapter | Complete (`v0.2.0` / `v1.0.0`) |
| 3 | Transactional outbox, tracking TTL cache, rate limiting, Prometheus `/metrics`, k6 + local profiler | Complete (`v1.0.0`) |
| 4 | Docker build check, validated AWS Terraform blueprint (ECR/ECS/Secrets/CloudWatch/Budgets), runbook | Complete (`v1.0.0` — ready to apply) |
| 5 | Offline-first Flutter client (`courierflow-mobile`) + Next.js ops console (`courierflow-web`) | Next |

## License

Licensed under the [MIT License](LICENSE).

## Author

**Muhidin Nasir** — Senior Mobile Application Engineer expanding into full-stack, AI, and cloud systems.
[Portfolio](https://muhidin-portfolio.vercel.app) · [GitHub](https://github.com/muhidinnasir) · [LinkedIn](https://www.linkedin.com/in/muhidin-nasir-796a72226)
