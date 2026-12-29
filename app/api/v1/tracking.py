"""Public non-PII shipment tracking endpoint with TTL cache and rate limiting."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.cache import get_tracking_cache, tracking_cache_key
from app.core.config import Settings, get_settings
from app.core.metrics import get_metrics
from app.core.middleware import AppError
from app.core.rate_limit import get_rate_limiter
from app.db.session import get_db
from app.schemas.shipment import PublicTrackingResponse
from app.services.shipment_service import get_public_tracking

router = APIRouter(prefix="/tracking", tags=["Tracking"])


@router.get("/{tracking_number}", response_model=PublicTrackingResponse)
def track_shipment(
    tracking_number: str,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> PublicTrackingResponse:
    if settings.rate_limit_enabled:
        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = get_rate_limiter().allow(
            f"tracking:{client_ip}",
            limit=settings.rate_limit_tracking_per_minute,
        )
        if not allowed:
            raise AppError(
                code="RATE_LIMIT_EXCEEDED",
                message="Too many tracking requests. Please retry shortly.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                details={"retry_after_seconds": retry_after},
            )

    cache = get_tracking_cache()
    key = tracking_cache_key(tracking_number)
    cached = cache.get(key)
    metrics = get_metrics()
    if cached is not None:
        metrics.record_cache(hit=True)
        response.headers["X-Cache"] = "HIT"
        return PublicTrackingResponse.model_validate(cached)

    metrics.record_cache(hit=False)
    result = get_public_tracking(db, tracking_number)
    cache.set(key, result.model_dump(mode="json"), settings.tracking_cache_ttl_seconds)
    response.headers["X-Cache"] = "MISS"
    return result
