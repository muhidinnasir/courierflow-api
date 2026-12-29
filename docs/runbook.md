# Operations Runbook — CourierFlow API

> **Status:** Operational reference for the Docker Compose stack and starter AWS Terraform blueprint in `infra/terraform/`. The AWS stack has **not** yet been applied to a live cloud account.

## 1. Local & Container Stack

```bash
# Start PostgreSQL 16, Redis 7, and API (runs migrations automatically)
docker compose up --build -d

# Check probes and Prometheus metrics
curl -s http://127.0.0.1:8000/health/live
curl -s http://127.0.0.1:8000/health/ready
curl -s http://127.0.0.1:8000/metrics | head -n 30

# Process pending transactional outbox events
python -m scripts.process_outbox
```

## 2. Database Migrations & Rollback

```bash
# Check current revision
alembic current

# Apply latest migrations
alembic upgrade head

# Roll back one step (verify data impact first!)
alembic downgrade -1
```

Always take an automated RDS snapshot before applying destructive schema changes in `staging` or `production`.

## 3. Incident Triage Playbook

| Symptom | First Checks | Action |
| --- | --- | --- |
| `/health/ready` returns `503` | Check PostgreSQL connectivity, RDS CPU/connections, recent migration logs | Fix DB reachability or rollback bad task revision in ECS |
| Rising `courierflow_outbox_pending_events` | Check outbox worker logs (`scripts/process_outbox.py`) | Restart worker; rows are idempotent and safe to replay |
| Surge in `429` responses | Inspect access logs by `X-Request-ID` and source IP | Confirm legitimate burst vs abuse; tune `RATE_LIMIT_*` env vars |
| Suspected token compromise | Look for `REFRESH_TOKEN_REUSED` errors in JSON logs | Entire token family auto-revokes; rotate `JWT_SECRET_KEY` if signing key exposed |

## 4. Rotating `JWT_SECRET_KEY`

1. Generate a strong secret (`openssl rand -base64 48`).
2. Store it in AWS Secrets Manager (`courierflow/<env>/jwt-secret-key`).
3. Trigger a rolling ECS service update (`aws ecs update-service --force-new-deployment`).
4. Note: rotating invalidates currently active 15-minute access tokens; users refresh or sign in again.

## 5. Estimated AWS Footprint (Reference Blueprint — `eu-central-1`)

*Rough on-demand estimates before Free Tier credits; verify in the AWS Pricing Calculator before applying Terraform.*

| Resource | Sizing | Est. Monthly Cost |
| --- | --- | --- |
| ECS Fargate (1 task) | 0.25 vCPU, 0.5 GB RAM | ~$9 |
| RDS PostgreSQL 16 | `db.t4g.micro` (20 GB gp3, encrypted) | ~$14 (eligible for Free Tier first 12 mo) |
| Application Load Balancer | 1 ALB | ~$18–22 |
| ECR + CloudWatch Logs + Secrets Manager | Low portfolio traffic | ~$2–5 |
| **Total (est. after Free Tier)** | | **~$43–50/mo** *(scale down / destroy after demo)* |
