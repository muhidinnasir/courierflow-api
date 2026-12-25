"""Authentication service with Argon2id hashing and refresh-token reuse detection."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.middleware import AppError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.models import RefreshToken, User, UserRole
from app.schemas.auth import TokenPairResponse, UserResponse


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _issue_token_pair(
    db: Session,
    *,
    user: User,
    settings: Settings,
    family_id: str | None = None,
) -> tuple[TokenPairResponse, RefreshToken]:
    now = datetime.now(UTC)
    access_token, expires_in = create_access_token(
        subject=user.id,
        role=user.role.value,
        settings=settings,
        now=now,
    )
    raw_refresh = generate_refresh_token()
    refresh_record = RefreshToken(
        user_id=user.id,
        family_id=family_id or str(uuid4()),
        token_hash=hash_token(raw_refresh),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh_record)
    db.flush()

    response = TokenPairResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )
    return response, refresh_record


def register_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: UserRole,
    settings: Settings,
) -> TokenPairResponse:
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise AppError(
            code="EMAIL_ALREADY_EXISTS",
            message="An account with this email already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.flush()

    tokens, _ = _issue_token_pair(db, user=user, settings=settings)
    db.commit()
    return tokens


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
) -> TokenPairResponse:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    tokens, _ = _issue_token_pair(db, user=user, settings=settings)
    db.commit()
    return tokens


def rotate_refresh_token(
    db: Session,
    *,
    raw_refresh_token: str,
    settings: Settings,
) -> TokenPairResponse:
    token_hash = hash_token(raw_refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is None:
        raise AppError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is invalid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    now = datetime.now(UTC)
    if record.revoked_at is not None:
        # Reuse of an already-rotated/revoked token indicates potential theft:
        # revoke the entire token family immediately.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == record.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise AppError(
            code="REFRESH_TOKEN_REUSED",
            message="Refresh token reuse detected. Session family has been revoked.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if _ensure_utc(record.expires_at) <= now:
        record.revoked_at = now
        db.commit()
        raise AppError(
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = db.get(User, record.user_id)
    if user is None:
        raise AppError(
            code="INVALID_REFRESH_TOKEN",
            message="Account no longer exists.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    tokens, replacement = _issue_token_pair(
        db,
        user=user,
        settings=settings,
        family_id=record.family_id,
    )
    record.revoked_at = now
    record.replaced_by_id = replacement.id
    db.commit()
    return tokens


def revoke_refresh_token(db: Session, *, raw_refresh_token: str) -> None:
    token_hash = hash_token(raw_refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        db.commit()
