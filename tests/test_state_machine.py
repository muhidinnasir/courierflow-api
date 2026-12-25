"""Unit tests for the explicit shipment status state machine."""

import pytest

from app.db.models import ShipmentStatus, UserRole
from app.domain.state_machine import can_transition, role_can_apply_transition


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ShipmentStatus.CREATED, ShipmentStatus.ASSIGNED),
        (ShipmentStatus.CREATED, ShipmentStatus.CANCELLED),
        (ShipmentStatus.ASSIGNED, ShipmentStatus.PICKED_UP),
        (ShipmentStatus.PICKED_UP, ShipmentStatus.IN_TRANSIT),
        (ShipmentStatus.IN_TRANSIT, ShipmentStatus.DELIVERED),
        (ShipmentStatus.IN_TRANSIT, ShipmentStatus.FAILED_DELIVERY),
        (ShipmentStatus.FAILED_DELIVERY, ShipmentStatus.IN_TRANSIT),
    ],
)
def test_valid_transitions(current: ShipmentStatus, target: ShipmentStatus) -> None:
    assert can_transition(current, target) is True


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ShipmentStatus.CREATED, ShipmentStatus.DELIVERED),
        (ShipmentStatus.PICKED_UP, ShipmentStatus.CANCELLED),
        (ShipmentStatus.DELIVERED, ShipmentStatus.IN_TRANSIT),
        (ShipmentStatus.CANCELLED, ShipmentStatus.ASSIGNED),
    ],
)
def test_invalid_transitions(current: ShipmentStatus, target: ShipmentStatus) -> None:
    assert can_transition(current, target) is False


def test_role_transition_permissions() -> None:
    assert role_can_apply_transition(UserRole.CUSTOMER, ShipmentStatus.CANCELLED) is True
    assert role_can_apply_transition(UserRole.CUSTOMER, ShipmentStatus.DELIVERED) is False
    assert role_can_apply_transition(UserRole.COURIER, ShipmentStatus.PICKED_UP) is True
    assert role_can_apply_transition(UserRole.COURIER, ShipmentStatus.CANCELLED) is False
    assert role_can_apply_transition(UserRole.DISPATCHER, ShipmentStatus.ASSIGNED) is True
