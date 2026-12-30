"""Courier lookup for the dispatch desk."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User, UserRole


def list_couriers(db: Session, *, limit: int, offset: int) -> tuple[list[User], int]:
    is_courier = User.role == UserRole.COURIER
    total = db.scalar(select(func.count(User.id)).where(is_courier)) or 0
    # Names repeat, so the id keeps pages from overlapping.
    stmt = (
        select(User).where(is_courier).order_by(User.full_name, User.id).limit(limit).offset(offset)
    )
    return list(db.scalars(stmt).all()), total
