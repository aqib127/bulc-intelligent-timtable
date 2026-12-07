from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.models.resources import User, UserRole

from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    RefreshRequest,
    LogoutResponse,
)

from app.schemas.user import UserResponse

from app.services.auth_service import (
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)

from app.api.dependencies.auth import get_current_user


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Authenticate students, teachers and administrators."""

    role = UserRole(request.role)

    if role == UserRole.STUDENT:
        query = select(User).where(
            User.enrollment_number == request.identifier,
            User.role == UserRole.STUDENT,
        )
    else:
        query = select(User).where(
            User.email == request.identifier,
            User.role == role,
        )

    result = await db.execute(query)
    user = result.scalar_one_or_none()

    invalid_login = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid login credentials.",
    )

    if user is None:
        raise invalid_login

    if not user.is_active:
        raise invalid_login

    if not verify_password(request.password, user.hashed_password):
        raise invalid_login

    return TokenResponse(
        access_token=create_access_token(
            user_id=user.id,
            role=user.role.value,
        ),
        refresh_token=create_refresh_token(
            user_id=user.id,
            role=user.role.value,
        ),
        expires_in=1800,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    request: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Generate new tokens using a valid refresh token."""

    payload = decode_token(request.refresh_token)

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=401,
            detail="A refresh token is required.",
        )

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid refresh token.",
        )

    user = await db.get(User, user_id)

    if (
        user is None
        or not user.is_active
        or payload.get("role") != user.role.value
    ):
        raise HTTPException(
            status_code=401,
            detail="Account is unavailable.",
        )

    return TokenResponse(
        access_token=create_access_token(
            user.id, user.role.value,
        ),
        refresh_token=create_refresh_token(
            user.id, user.role.value,
        ),
        expires_in=1800,
    )


@router.get("/me", response_model=UserResponse)
async def get_my_profile(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return the currently authenticated user's profile."""

    return current_user


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Client-side logout. Frontend discards tokens."""

    return LogoutResponse(
        message="Logout successful. Please discard your tokens."
    )
