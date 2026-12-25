"""Shipment, tracking, analytics, and dispatch assistant schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ShipmentStatus


class ShipmentCreateRequest(BaseModel):
    origin_city: str = Field(min_length=2, max_length=120)
    destination_city: str = Field(min_length=2, max_length=120)
    recipient_name: str = Field(min_length=2, max_length=160)
    recipient_phone: str = Field(min_length=7, max_length=40)
    package_weight_kg: float = Field(gt=0, le=5000)
    declared_value_usd: float = Field(ge=0, le=1_000_000, default=0.0)
    priority: Literal["standard", "express"] = "standard"
    notes: str | None = Field(default=None, max_length=1000)


class ShipmentAssignRequest(BaseModel):
    courier_id: str = Field(min_length=1, max_length=36)
    note: str | None = Field(default=None, max_length=500)


class ShipmentTransitionRequest(BaseModel):
    status: ShipmentStatus
    hub_city: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)


class ShipmentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    previous_status: str | None
    new_status: str
    actor_id: str
    hub_city: str | None
    note: str | None
    created_at: datetime


class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tracking_number: str
    customer_id: str
    assigned_courier_id: str | None
    status: ShipmentStatus
    origin_city: str
    destination_city: str
    recipient_name: str
    recipient_phone: str
    package_weight_kg: float
    declared_value_usd: float
    priority: str
    sla_due_at: datetime
    delivered_at: datetime | None
    version: int
    notes: str | None
    created_at: datetime
    updated_at: datetime
    events: list[ShipmentEventResponse] = Field(default_factory=list)


class PublicTrackingMilestone(BaseModel):
    status: str
    hub_city: str | None
    occurred_at: datetime


class PublicTrackingResponse(BaseModel):
    """Non-PII public view intentionally omitting recipient name and phone."""

    tracking_number: str
    status: ShipmentStatus
    origin_city: str
    destination_city: str
    priority: str
    milestones: list[PublicTrackingMilestone]


class AnalyticsSummaryResponse(BaseModel):
    total_shipments: int
    counts_by_status: dict[str, int]
    delivered_on_time: int
    delivered_total: int
    on_time_rate_percent: float | None
    active_courier_assignments: int


class TriageResponse(BaseModel):
    tracking_number: str
    risk_level: str
    reason_codes: list[str]
    recommended_action: str
    engine: str
    hours_to_sla: float


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    shipment_id: str | None = Field(default=None, max_length=36)
    top_k: int = Field(default=3, ge=1, le=5)


class CitationResponse(BaseModel):
    citation: str
    title: str
    section: str
    score: float


class ToolCallResponse(BaseModel):
    tool: str
    arguments: dict[str, str]
    result: dict[str, object]


class AssistantAskResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    tool_calls: list[ToolCallResponse]
    engine: str
    abstained: bool
