# ADR 0001: Modular Monolith with SQLAlchemy 2.0 and Alembic

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

The initial CourierFlow backend needs strong domain boundaries (auth, shipments, tracking, analytics, assistant) and clean PostgreSQL support without paying premature distributed-systems complexity.

## Decision

Build a **modular monolith** in FastAPI separating `api/`, `services/`, `domain/`, `schemas/`, `db/`, and `core/`. Use SQLAlchemy 2.0 with typed `Mapped` columns and Alembic migrations so schemas stay explicit, portable between local SQLite tests and PostgreSQL 16 in Docker/CI/production.

## Trade-offs

- **Gain:** Simple local setup, atomic transactions across shipment + audit event + idempotency records, low operational overhead.
- **Cost:** Independent scaling of tracking reads vs dispatch writes waits until traffic warrants extracting a read/notification worker.
