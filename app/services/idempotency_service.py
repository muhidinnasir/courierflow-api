"""Durable idempotency key lookup and persistence for safe retried mutations."""

import hashlib
import json
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.middleware import AppError
from app.db.models import IdempotencyRecord


def compute_request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_idempotent_response(
    db: Session,
    *,
    user_id: str,
    route: str,
    key: str,
    request_hash: str,
) -> tuple[int, dict[str, Any]] | None:
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.route == route,
            IdempotencyRecord.key == key,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise AppError(
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="Idempotency-Key was already used with a different request payload.",
            status_code=status.HTTP_409_CONFLICT,
        )
    return record.status_code, json.loads(record.response_body)


def save_idempotent_response(
    db: Session,
    *,
    user_id: str,
    route: str,
    key: str,
    request_hash: str,
    status_code: int,
    response_payload: dict[str, Any],
) -> None:
    db.add(
        IdempotencyRecord(
            user_id=user_id,
            route=route,
            key=key,
            request_hash=request_hash,
            status_code=status_code,
            response_body=json.dumps(response_payload, default=str),
        )
    )
