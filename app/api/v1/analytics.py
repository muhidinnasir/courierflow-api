"""Dispatcher and admin analytics summary endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.models import User, UserRole
from app.db.session import get_db
from app.schemas.shipment import AnalyticsSummaryResponse
from app.services.shipment_service import get_analytics_summary

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def summary(
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryResponse:
    return get_analytics_summary(db)
