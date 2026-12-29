"""Authentication endpoints: register, login, refresh rotation, logout, and me."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.middleware import AppError
from app.core.rate_limit import get_rate_limiter
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserResponse,
)
from app.services.auth_service import (
    login_user,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _enforce_auth_rate_limit(request: Request, settings: Settings, bucket: str) -> None:
    if not settings.rate_limit_enabled:
        return
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = get_rate_limiter().allow(
        f"auth:{bucket}:{client_ip}",
        limit=settings.rate_limit_auth_per_minute,
    )
    if not allowed:
        raise AppError(
            code="RATE_LIMIT_EXCEEDED",
            message="Too many authentication attempts. Please retry shortly.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry_after},
        )


@router.post("/register", response_model=TokenPairResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> TokenPairResponse:
    _enforce_auth_rate_limit(request, settings, "register")
    return register_user(
        db,
        email=str(payload.email),
        full_name=payload.full_name,
        password=payload.password,
        role=payload.role,
        settings=settings,
    )


@router.post("/login", response_model=TokenPairResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> TokenPairResponse:
    _enforce_auth_rate_limit(request, settings, "login")
    return login_user(
        db,
        email=str(payload.email),
        password=payload.password,
        settings=settings,
    )


@router.post("/refresh", response_model=TokenPairResponse)
def refresh(
    payload: RefreshRequest,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> TokenPairResponse:
    return rotate_refresh_token(
        db,
        raw_refresh_token=payload.refresh_token,
        settings=settings,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: LogoutRequest,
    db: Session = Depends(get_db),
) -> Response:
    revoke_refresh_token(db, raw_refresh_token=payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
