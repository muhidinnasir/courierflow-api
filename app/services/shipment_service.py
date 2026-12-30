"""Shipment lifecycle, audit trail, tracking, and analytics business logic."""

import json
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.cache import get_tracking_cache, tracking_cache_key
from app.core.middleware import AppError
from app.db.models import OutboxEvent, Shipment, ShipmentEvent, ShipmentStatus, User, UserRole
from app.domain.dispatch_advisor import ShipmentSnapshot
from app.domain.state_machine import (
    allowed_next_statuses,
    can_transition,
    role_can_apply_transition,
)
from app.schemas.shipment import (
    AnalyticsSummaryResponse,
    PublicTrackingMilestone,
    PublicTrackingResponse,
    ShipmentAssignRequest,
    ShipmentCreateRequest,
    ShipmentTransitionRequest,
)


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _generate_tracking_number() -> str:
    stamp = datetime.now(UTC).strftime("%y%m%d")
    suffix = secrets.token_hex(4).upper()
    return f"CF-{stamp}-{suffix}"


def _sla_deadline(priority: str, now: datetime) -> datetime:
    return now + (timedelta(hours=24) if priority == "express" else timedelta(hours=72))


def get_shipment_with_events(db: Session, shipment_id: str) -> Shipment:
    # Without populate_existing, a shipment this session has already loaded keeps its old event
    # list, and the event just recorded is missing. Flush pending changes before calling this.
    shipment = db.scalar(
        select(Shipment)
        .options(selectinload(Shipment.events))
        .where(Shipment.id == shipment_id)
        .execution_options(populate_existing=True)
    )
    if shipment is None:
        raise AppError(
            code="SHIPMENT_NOT_FOUND",
            message="Shipment not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return shipment


def assert_can_view_shipment(user: User, shipment: Shipment) -> None:
    if user.role in {UserRole.ADMIN, UserRole.DISPATCHER}:
        return
    if user.role == UserRole.CUSTOMER and shipment.customer_id == user.id:
        return
    if user.role == UserRole.COURIER and shipment.assigned_courier_id == user.id:
        return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to access this shipment.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


def create_shipment(
    db: Session,
    *,
    actor: User,
    payload: ShipmentCreateRequest,
) -> Shipment:
    if actor.role not in {UserRole.CUSTOMER, UserRole.DISPATCHER, UserRole.ADMIN}:
        raise AppError(
            code="FORBIDDEN",
            message="Couriers cannot create new shipments.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    now = datetime.now(UTC)
    shipment = Shipment(
        tracking_number=_generate_tracking_number(),
        customer_id=actor.id,
        status=ShipmentStatus.CREATED,
        origin_city=payload.origin_city.strip(),
        destination_city=payload.destination_city.strip(),
        recipient_name=payload.recipient_name.strip(),
        recipient_phone=payload.recipient_phone.strip(),
        package_weight_kg=payload.package_weight_kg,
        declared_value_usd=payload.declared_value_usd,
        priority=payload.priority,
        sla_due_at=_sla_deadline(payload.priority, now),
        notes=payload.notes.strip() if payload.notes else None,
        version=1,
    )
    db.add(shipment)
    db.flush()

    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            actor_id=actor.id,
            previous_status=None,
            new_status=ShipmentStatus.CREATED.value,
            hub_city=shipment.origin_city,
            note="Shipment registered.",
        )
    )
    db.add(
        OutboxEvent(
            aggregate_type="shipment",
            aggregate_id=shipment.id,
            event_type="shipment.created",
            payload_json=json.dumps(
                {
                    "shipment_id": shipment.id,
                    "tracking_number": shipment.tracking_number,
                    "status": shipment.status.value,
                    "priority": shipment.priority,
                }
            ),
        )
    )
    db.flush()
    return get_shipment_with_events(db, shipment.id)


def list_shipments(
    db: Session,
    *,
    actor: User,
    status_filter: ShipmentStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Shipment], int]:
    stmt = select(Shipment).options(selectinload(Shipment.events))
    count_stmt = select(func.count(Shipment.id))

    if actor.role == UserRole.CUSTOMER:
        stmt = stmt.where(Shipment.customer_id == actor.id)
        count_stmt = count_stmt.where(Shipment.customer_id == actor.id)
    elif actor.role == UserRole.COURIER:
        stmt = stmt.where(Shipment.assigned_courier_id == actor.id)
        count_stmt = count_stmt.where(Shipment.assigned_courier_id == actor.id)

    if status_filter is not None:
        stmt = stmt.where(Shipment.status == status_filter)
        count_stmt = count_stmt.where(Shipment.status == status_filter)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(stmt.order_by(Shipment.created_at.desc()).limit(limit).offset(offset)).all()
    )
    return items, total


def assign_courier(
    db: Session,
    *,
    actor: User,
    shipment_id: str,
    payload: ShipmentAssignRequest,
) -> Shipment:
    if actor.role not in {UserRole.DISPATCHER, UserRole.ADMIN}:
        raise AppError(
            code="FORBIDDEN",
            message="Only dispatchers or admins can assign couriers.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    shipment = get_shipment_with_events(db, shipment_id)
    courier = db.get(User, payload.courier_id)
    if courier is None or courier.role != UserRole.COURIER:
        raise AppError(
            code="COURIER_NOT_FOUND",
            message="Target user does not exist or is not a courier.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if not can_transition(shipment.status, ShipmentStatus.ASSIGNED):
        raise AppError(
            code="INVALID_TRANSITION",
            message=f"Cannot assign shipment from status '{shipment.status.value}'.",
            status_code=status.HTTP_409_CONFLICT,
            details={"allowed": [s.value for s in allowed_next_statuses(shipment.status)]},
        )

    previous = shipment.status
    shipment.assigned_courier_id = courier.id
    shipment.status = ShipmentStatus.ASSIGNED
    shipment.version += 1
    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            actor_id=actor.id,
            previous_status=previous.value,
            new_status=ShipmentStatus.ASSIGNED.value,
            hub_city=shipment.origin_city,
            note=payload.note or f"Assigned to courier {courier.full_name}.",
        )
    )
    db.add(
        OutboxEvent(
            aggregate_type="shipment",
            aggregate_id=shipment.id,
            event_type="shipment.assigned",
            payload_json=json.dumps(
                {
                    "shipment_id": shipment.id,
                    "tracking_number": shipment.tracking_number,
                    "courier_id": courier.id,
                    "status": shipment.status.value,
                }
            ),
        )
    )
    db.commit()
    get_tracking_cache().delete(tracking_cache_key(shipment.tracking_number))
    return get_shipment_with_events(db, shipment.id)


def transition_shipment(
    db: Session,
    *,
    actor: User,
    shipment_id: str,
    payload: ShipmentTransitionRequest,
) -> Shipment:
    shipment = get_shipment_with_events(db, shipment_id)

    if actor.role == UserRole.CUSTOMER and shipment.customer_id != actor.id:
        raise AppError(
            code="FORBIDDEN",
            message="Customers can only modify their own shipments.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if actor.role == UserRole.COURIER and shipment.assigned_courier_id != actor.id:
        raise AppError(
            code="FORBIDDEN",
            message="Couriers can only update shipments assigned to them.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not role_can_apply_transition(actor.role, payload.status):
        raise AppError(
            code="FORBIDDEN_TRANSITION",
            message=(
                f"Role '{actor.role.value}' cannot transition a shipment "
                f"to '{payload.status.value}'."
            ),
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not can_transition(shipment.status, payload.status):
        raise AppError(
            code="INVALID_TRANSITION",
            message=(
                f"Cannot transition shipment from '{shipment.status.value}' "
                f"to '{payload.status.value}'."
            ),
            status_code=status.HTTP_409_CONFLICT,
            details={"allowed": [s.value for s in allowed_next_statuses(shipment.status)]},
        )
    if payload.status == ShipmentStatus.ASSIGNED:
        raise AppError(
            code="COURIER_REQUIRED",
            message="Use the assign endpoint, which takes the courier, to assign this shipment.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    previous = shipment.status
    shipment.status = payload.status
    shipment.version += 1
    if payload.status == ShipmentStatus.DELIVERED:
        shipment.delivered_at = datetime.now(UTC)

    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            actor_id=actor.id,
            previous_status=previous.value,
            new_status=payload.status.value,
            hub_city=payload.hub_city.strip() if payload.hub_city else None,
            note=payload.note.strip() if payload.note else None,
        )
    )
    db.add(
        OutboxEvent(
            aggregate_type="shipment",
            aggregate_id=shipment.id,
            event_type="shipment.transitioned",
            payload_json=json.dumps(
                {
                    "shipment_id": shipment.id,
                    "tracking_number": shipment.tracking_number,
                    "previous_status": previous.value,
                    "new_status": payload.status.value,
                    "hub_city": payload.hub_city.strip() if payload.hub_city else None,
                }
            ),
        )
    )
    db.commit()
    get_tracking_cache().delete(tracking_cache_key(shipment.tracking_number))
    return get_shipment_with_events(db, shipment.id)


def get_public_tracking(db: Session, tracking_number: str) -> PublicTrackingResponse:
    shipment = db.scalar(
        select(Shipment)
        .options(selectinload(Shipment.events))
        .where(Shipment.tracking_number == tracking_number.strip().upper())
    )
    if shipment is None:
        raise AppError(
            code="SHIPMENT_NOT_FOUND",
            message="Tracking number not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return PublicTrackingResponse(
        tracking_number=shipment.tracking_number,
        status=shipment.status,
        origin_city=shipment.origin_city,
        destination_city=shipment.destination_city,
        priority=shipment.priority,
        milestones=[
            PublicTrackingMilestone(
                status=event.new_status,
                hub_city=event.hub_city,
                occurred_at=event.created_at,
            )
            for event in shipment.events
        ],
    )


def get_analytics_summary(db: Session) -> AnalyticsSummaryResponse:
    rows = db.execute(
        select(Shipment.status, func.count(Shipment.id)).group_by(Shipment.status)
    ).all()
    counts = {row[0].value: int(row[1]) for row in rows}
    total = sum(counts.values())

    delivered_rows = list(
        db.scalars(
            select(Shipment).where(
                Shipment.status == ShipmentStatus.DELIVERED,
                Shipment.delivered_at.is_not(None),
            )
        ).all()
    )
    delivered_total = len(delivered_rows)
    delivered_on_time = sum(
        1
        for item in delivered_rows
        if item.delivered_at is not None
        and _ensure_utc(item.delivered_at) <= _ensure_utc(item.sla_due_at)
    )
    on_time_rate = (
        round((delivered_on_time / delivered_total) * 100.0, 2) if delivered_total > 0 else None
    )

    active_statuses = {
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.PICKED_UP,
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.FAILED_DELIVERY,
    }
    active_assignments = (
        db.scalar(
            select(func.count(Shipment.id)).where(
                Shipment.assigned_courier_id.is_not(None),
                Shipment.status.in_(active_statuses),
            )
        )
        or 0
    )

    return AnalyticsSummaryResponse(
        total_shipments=total,
        counts_by_status=counts,
        delivered_on_time=delivered_on_time,
        delivered_total=delivered_total,
        on_time_rate_percent=on_time_rate,
        active_courier_assignments=int(active_assignments),
    )


def build_shipment_snapshot(shipment: Shipment) -> ShipmentSnapshot:
    failed_attempts = sum(
        1 for event in shipment.events if event.new_status == ShipmentStatus.FAILED_DELIVERY.value
    )
    return ShipmentSnapshot(
        tracking_number=shipment.tracking_number,
        status=shipment.status,
        priority=shipment.priority,
        origin_city=shipment.origin_city,
        destination_city=shipment.destination_city,
        sla_due_at=shipment.sla_due_at,
        failed_attempts=failed_attempts,
        has_assigned_courier=shipment.assigned_courier_id is not None,
    )
