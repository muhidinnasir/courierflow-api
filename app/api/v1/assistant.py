"""Dispatch triage endpoint backed by a pluggable advisor protocol."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.models import User, UserRole
from app.db.session import get_db
from app.domain.dispatch_advisor import DispatchAdvisor, RuleBasedDispatchAdvisor
from app.schemas.shipment import TriageResponse
from app.services.shipment_service import build_shipment_snapshot, get_shipment_with_events

router = APIRouter(prefix="/assistant", tags=["Dispatch Assistant"])


def get_dispatch_advisor() -> DispatchAdvisor:
    return RuleBasedDispatchAdvisor()


@router.get("/triage/{shipment_id}", response_model=TriageResponse)
def triage_shipment(
    shipment_id: str,
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    advisor: DispatchAdvisor = Depends(get_dispatch_advisor),
) -> TriageResponse:
    shipment = get_shipment_with_events(db, shipment_id)
    recommendation = advisor.evaluate(build_shipment_snapshot(shipment))
    return TriageResponse(
        tracking_number=recommendation.tracking_number,
        risk_level=recommendation.risk_level,
        reason_codes=recommendation.reason_codes,
        recommended_action=recommendation.recommended_action,
        engine=recommendation.engine,
        hours_to_sla=recommendation.hours_to_sla,
    )
