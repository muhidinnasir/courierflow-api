"""Idempotent transactional outbox relay worker.

Polls unpublished rows from outbox_events, emits structured JSON records (or forwards
to a downstream broker publisher callable), and marks each row published atomically.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import configure_logging
from app.db.models import OutboxEvent
from app.db.session import get_session_factory

logger = logging.getLogger("courierflow.outbox")


def default_publisher(event: OutboxEvent) -> None:
    logger.info(
        "outbox_event_published",
        extra={
            "request_id": event.id,
            "path": event.event_type,
        },
    )


def enqueue_outbox_event(
    db: Session,
    *,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict[str, object],
) -> OutboxEvent:
    event = OutboxEvent(
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload_json=json.dumps(payload, default=str),
    )
    db.add(event)
    return event


def process_pending_outbox(
    db: Session,
    *,
    batch_size: int = 50,
    publisher: Callable[[OutboxEvent], None] | None = None,
) -> int:
    publish_fn = publisher or default_publisher
    rows = list(
        db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at.asc())
            .limit(batch_size)
        ).all()
    )
    now = datetime.now(UTC)
    published_count = 0
    for row in rows:
        row.attempts += 1
        publish_fn(row)
        row.published_at = now
        published_count += 1
    if published_count:
        db.commit()
    return published_count


def main() -> None:
    configure_logging("INFO")
    with get_session_factory()() as db:
        count = process_pending_outbox(db)
        print(f"Published {count} outbox event(s).")


if __name__ == "__main__":
    main()
