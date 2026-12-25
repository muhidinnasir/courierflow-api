"""Explicit shipment lifecycle state machine and role transition guards."""

from app.db.models import ShipmentStatus, UserRole

ALLOWED_TRANSITIONS: dict[ShipmentStatus, frozenset[ShipmentStatus]] = {
    ShipmentStatus.CREATED: frozenset({ShipmentStatus.ASSIGNED, ShipmentStatus.CANCELLED}),
    ShipmentStatus.ASSIGNED: frozenset({ShipmentStatus.PICKED_UP, ShipmentStatus.CANCELLED}),
    ShipmentStatus.PICKED_UP: frozenset({ShipmentStatus.IN_TRANSIT}),
    ShipmentStatus.IN_TRANSIT: frozenset(
        {ShipmentStatus.DELIVERED, ShipmentStatus.FAILED_DELIVERY}
    ),
    ShipmentStatus.FAILED_DELIVERY: frozenset(
        {ShipmentStatus.IN_TRANSIT, ShipmentStatus.CANCELLED}
    ),
    ShipmentStatus.DELIVERED: frozenset(),
    ShipmentStatus.CANCELLED: frozenset(),
}

TERMINAL_STATUSES: frozenset[ShipmentStatus] = frozenset(
    {ShipmentStatus.DELIVERED, ShipmentStatus.CANCELLED}
)


def can_transition(current: ShipmentStatus, target: ShipmentStatus) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


def allowed_next_statuses(current: ShipmentStatus) -> list[ShipmentStatus]:
    return sorted(ALLOWED_TRANSITIONS.get(current, frozenset()), key=lambda s: s.value)


def role_can_apply_transition(role: UserRole, target: ShipmentStatus) -> bool:
    if role in {UserRole.ADMIN, UserRole.DISPATCHER}:
        return True
    if role == UserRole.COURIER:
        return target in {
            ShipmentStatus.PICKED_UP,
            ShipmentStatus.IN_TRANSIT,
            ShipmentStatus.FAILED_DELIVERY,
            ShipmentStatus.DELIVERED,
        }
    if role == UserRole.CUSTOMER:
        return target == ShipmentStatus.CANCELLED
    return False
