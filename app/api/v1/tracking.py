"""Public non-PII shipment tracking endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.shipment import PublicTrackingResponse
from app.services.shipment_service import get_public_tracking

router = APIRouter(prefix="/tracking", tags=["Tracking"])


@router.get("/{tracking_number}", response_model=PublicTrackingResponse)
def track_shipment(
    tracking_number: str,
    db: Session = Depends(get_db),
) -> PublicTrackingResponse:
    return get_public_tracking(db, tracking_number)
