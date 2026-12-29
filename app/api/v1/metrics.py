"""Prometheus-compatible operational metrics endpoint."""

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.metrics import get_metrics
from app.db.models import OutboxEvent
from app.db.session import get_db

router = APIRouter(tags=["Observability"])


@router.get("/metrics", response_class=PlainTextResponse)
def metrics_endpoint(db: Session = Depends(get_db)) -> PlainTextResponse:
    pending = (
        db.scalar(select(func.count(OutboxEvent.id)).where(OutboxEvent.published_at.is_(None))) or 0
    )
    return PlainTextResponse(
        content=get_metrics().render_prometheus(outbox_pending=int(pending)),
        media_type="text/plain; version=0.0.4",
    )
