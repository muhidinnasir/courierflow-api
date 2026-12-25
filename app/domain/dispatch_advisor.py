"""Pluggable dispatch triage advisor interface and deterministic baseline.

Month 1 ships a deterministic rule-based advisor with no external LLM dependency.
Month 2 swaps in an LLM + pgvector RAG implementation behind the same Protocol
(see docs/adr/0004-pluggable-dispatch-advisor.md).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.db.models import ShipmentStatus


@dataclass(frozen=True)
class ShipmentSnapshot:
    tracking_number: str
    status: ShipmentStatus
    priority: str
    origin_city: str
    destination_city: str
    sla_due_at: datetime
    failed_attempts: int
    has_assigned_courier: bool


@dataclass(frozen=True)
class TriageRecommendation:
    tracking_number: str
    risk_level: str
    reason_codes: list[str]
    recommended_action: str
    engine: str
    hours_to_sla: float


class DispatchAdvisor(Protocol):
    def evaluate(
        self, snapshot: ShipmentSnapshot, now: datetime | None = None
    ) -> TriageRecommendation: ...


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class RuleBasedDispatchAdvisor:
    """Deterministic SLA and exception risk classifier."""

    engine_name = "rule-based-v1"

    def evaluate(
        self,
        snapshot: ShipmentSnapshot,
        now: datetime | None = None,
    ) -> TriageRecommendation:
        current_time = now or datetime.now(UTC)
        hours_to_sla = round(
            (_ensure_utc(snapshot.sla_due_at) - current_time).total_seconds() / 3600, 2
        )
        reasons: list[str] = []

        if snapshot.status in {ShipmentStatus.DELIVERED, ShipmentStatus.CANCELLED}:
            return TriageRecommendation(
                tracking_number=snapshot.tracking_number,
                risk_level="none",
                reason_codes=["TERMINAL_STATUS"],
                recommended_action="No action required; shipment is in a terminal state.",
                engine=self.engine_name,
                hours_to_sla=hours_to_sla,
            )

        score = 0
        if snapshot.failed_attempts > 0:
            reasons.append("PREVIOUS_DELIVERY_FAILURE")
            score += 2
        if snapshot.status == ShipmentStatus.FAILED_DELIVERY:
            reasons.append("CURRENTLY_FAILED_DELIVERY")
            score += 2
        if snapshot.status == ShipmentStatus.CREATED and not snapshot.has_assigned_courier:
            reasons.append("UNASSIGNED_SHIPMENT")
            score += 1
        if hours_to_sla < 0:
            reasons.append("SLA_BREACHED")
            score += 3
        elif hours_to_sla <= 6:
            reasons.append("SLA_DUE_SOON")
            score += 2
        if snapshot.priority == "express":
            reasons.append("EXPRESS_PRIORITY")
            score += 1

        if score >= 4:
            risk_level = "high"
        elif score >= 2:
            risk_level = "medium"
        else:
            risk_level = "low"

        if "SLA_BREACHED" in reasons:
            action = "Escalate immediately to regional dispatcher and notify recipient."
        elif "CURRENTLY_FAILED_DELIVERY" in reasons:
            action = "Verify recipient availability and schedule a re-delivery attempt."
        elif "UNASSIGNED_SHIPMENT" in reasons:
            action = (
                f"Assign an available courier operating between "
                f"{snapshot.origin_city} and {snapshot.destination_city}."
            )
        elif "SLA_DUE_SOON" in reasons:
            action = "Confirm courier ETA and prioritize final-mile routing."
        else:
            action = "Continue standard monitoring."

        return TriageRecommendation(
            tracking_number=snapshot.tracking_number,
            risk_level=risk_level,
            reason_codes=reasons or ["ON_TRACK"],
            recommended_action=action,
            engine=self.engine_name,
            hours_to_sla=hours_to_sla,
        )
