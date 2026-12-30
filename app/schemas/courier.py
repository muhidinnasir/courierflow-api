"""Courier listing schemas."""

from pydantic import BaseModel, ConfigDict


class CourierResponse(BaseModel):
    """What a dispatcher needs to pick a courier. `id` is the `courier_id` for `/assign`."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
