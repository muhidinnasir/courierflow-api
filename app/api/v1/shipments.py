"""Shipment management endpoints with RBAC, state machine, and idempotency support."""

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import ShipmentStatus, User
from app.db.session import get_db
from app.schemas.common import Page
from app.schemas.shipment import (
    ShipmentAssignRequest,
    ShipmentCreateRequest,
    ShipmentResponse,
    ShipmentTransitionRequest,
)
from app.services.idempotency_service import (
    compute_request_hash,
    lookup_idempotent_response,
    save_idempotent_response,
)
from app.services.shipment_service import (
    assert_can_view_shipment,
    assign_courier,
    create_shipment,
    get_shipment_with_events,
    list_shipments,
    transition_shipment,
)

router = APIRouter(prefix="/shipments", tags=["Shipments"])


@router.post("", response_model=ShipmentResponse, status_code=status.HTTP_201_CREATED)
def create_shipment_endpoint(
    payload: ShipmentCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    route_key = "POST /api/v1/shipments"
    request_hash = compute_request_hash(payload.model_dump(mode="json"))

    if idempotency_key:
        cached = lookup_idempotent_response(
            db,
            user_id=current_user.id,
            route=route_key,
            key=idempotency_key,
            request_hash=request_hash,
        )
        if cached is not None:
            cached_status, cached_body = cached
            return JSONResponse(
                status_code=cached_status,
                content=cached_body,
                headers={"X-Idempotent-Replay": "true"},
            )

    shipment = create_shipment(db, actor=current_user, payload=payload)
    response_body = ShipmentResponse.model_validate(shipment).model_dump(mode="json")

    if idempotency_key:
        save_idempotent_response(
            db,
            user_id=current_user.id,
            route=route_key,
            key=idempotency_key,
            request_hash=request_hash,
            status_code=status.HTTP_201_CREATED,
            response_payload=response_body,
        )

    db.commit()
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=response_body)


@router.get("", response_model=Page[ShipmentResponse])
def list_shipments_endpoint(
    status_filter: ShipmentStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[ShipmentResponse]:
    items, total = list_shipments(
        db,
        actor=current_user,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return Page[ShipmentResponse](
        items=[ShipmentResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{shipment_id}", response_model=ShipmentResponse)
def get_shipment_endpoint(
    shipment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    shipment = get_shipment_with_events(db, shipment_id)
    assert_can_view_shipment(current_user, shipment)
    return ShipmentResponse.model_validate(shipment)


@router.post("/{shipment_id}/assign", response_model=ShipmentResponse)
def assign_courier_endpoint(
    shipment_id: str,
    payload: ShipmentAssignRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    shipment = assign_courier(db, actor=current_user, shipment_id=shipment_id, payload=payload)
    return ShipmentResponse.model_validate(shipment)


@router.post("/{shipment_id}/transitions", response_model=ShipmentResponse)
def transition_shipment_endpoint(
    shipment_id: str,
    payload: ShipmentTransitionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShipmentResponse:
    shipment = transition_shipment(
        db,
        actor=current_user,
        shipment_id=shipment_id,
        payload=payload,
    )
    return ShipmentResponse.model_validate(shipment)
