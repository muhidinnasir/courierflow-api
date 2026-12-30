"""Aggregate router for API v1."""

from fastapi import APIRouter

from app.api.v1 import analytics, assistant, auth, couriers, health, shipments, tracking

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(couriers.router)
api_v1_router.include_router(shipments.router)
api_v1_router.include_router(tracking.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(assistant.router)
