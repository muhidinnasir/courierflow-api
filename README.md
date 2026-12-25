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
    API --> Advisor["DispatchAdvisor Port<br/>(Rule-based v1 -> LLM/RAG v2)"]
```

Full C4 diagrams, state machine, failure modes, and capacity notes live in [`docs/architecture.md`](docs/architecture.md), alongside four Architecture Decision Records in [`docs/adr/`](docs/adr/).

## What It Demonstrates

- **Authentication & RBAC:** Argon2id hashing, short-lived JWT access tokens, opaque refresh tokens hashed with SHA-256, rotation with **family-wide reuse detection**, and public signup blocked from privileged roles (`dispatcher`, `admin`).
- **Domain Integrity:** Explicit shipment lifecycle state machine (`created -> assigned -> picked_up -> in_transit -> failed_delivery / delivered / cancelled`) with role-gated transitions and `409 Conflict` responses on invalid moves.
- **Idempotency:** Optional `Idempotency-Key` header on `POST /api/v1/shipments` backed by a durable DB table; identical retries replay the original response with `X-Idempotent-Replay: true`, while modified payloads fail with `409 Conflict`.
- **Auditability & Privacy:** Append-only `shipment_events` log for every change, plus a public non-PII tracking endpoint that strips recipient name and phone.
- **Observability & Fail-Fast Config:** Structured JSON logs with `X-Request-ID`, security response headers, liveness/readiness probes, and startup validation refusing default secrets or SQLite in `staging`/`production`.
- **Pluggable AI Readiness:** `DispatchAdvisor` Protocol with a deterministic `rule-based-v1` SLA triage classifier (`GET /api/v1/assistant/triage/{shipment_id}`) ready to be swapped for an LLM + `pgvector` RAG adapter in the next roadmap phase.
- **Migrations, Docker, CI & IaC Starter:** Alembic migrations tested round-trip (`upgrade -> downgrade -> upgrade`) against PostgreSQL 16 in GitHub Actions, multi-stage non-root `Dockerfile`, `docker-compose.yml`, and a starter AWS Terraform blueprint in [`infra/terraform/`](infra/terraform/).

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
| `POST /api/v1/shipments` | `customer`, `dispatcher`, `admin` | Register shipment (supports `Idempotency-Key`) |
| `GET /api/v1/shipments` | Authenticated (scoped by role) | Paginated shipment listing with `?status=` filter |
| `GET /api/v1/shipments/{id}` | Owner, assigned courier, `dispatcher`, `admin` | Shipment details + append-only event history |
| `POST /api/v1/shipments/{id}/assign` | `dispatcher`, `admin` | Assign courier and move `created -> assigned` |
| `POST /api/v1/shipments/{id}/transitions` | Role-gated | Apply validated state transition |
| `GET /api/v1/tracking/{tracking_number}` | Public | Non-PII milestone timeline |
| `GET /api/v1/analytics/summary` | `dispatcher`, `admin` | Status counts, on-time SLA rate, active workload |
| `GET /api/v1/assistant/triage/{id}` | `dispatcher`, `admin` | SLA risk score & recommended action (`rule-based-v1`) |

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
| 1 | Core dispatch API, auth rotation, state machine, idempotency, Alembic, CI | Complete |
| 2 | AI dispatch assistant (`pgvector` RAG + tool calling + streaming behind `DispatchAdvisor`) | Planned |
| 3 | Expanded system design pack (load profile, Redis rate limiter, event bus ADR) | Planned |
| 4 | Live AWS deployment (Terraform RDS/ECS/CloudWatch + cost & runbook) | Planned |
| 5 | Offline-first Flutter mobile client consuming this API + OWASP MASVS checklist | Planned |

## License

Licensed under the [MIT License](LICENSE).

## Author

**Muhidin Nasir** — Senior Mobile Application Engineer expanding into full-stack, AI, and cloud systems.
[Portfolio](https://muhidin-portfolio.vercel.app) · [GitHub](https://github.com/muhidinnasir) · [LinkedIn](https://www.linkedin.com/in/muhidin-nasir-796a72226)
