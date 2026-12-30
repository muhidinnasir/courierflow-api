"""Courier listing endpoint for dispatchers and admins."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.models import User, UserRole
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.courier import CourierResponse
from app.services.courier_service import list_couriers

router = APIRouter(prefix="/couriers", tags=["Couriers"])


@router.get("", response_model=Page[CourierResponse])
def list_couriers_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Page[CourierResponse]:
    items, total = list_couriers(db, limit=limit, offset=offset)
    return Page[CourierResponse](
        items=[CourierResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )
