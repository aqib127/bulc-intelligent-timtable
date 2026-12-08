from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.resources import User, UserRole
from app.schemas.auth import (
    LoginRequest, TokenResponse, RefreshRequest, LogoutResponse,
)
from app.schemas.user import UserResponse
from app.services.auth_service import (
    verify_password, hash_password,
    create_access_token, create_refresh_token, decode_token,
)
from app.api.dependencies.auth import get_current_user


router = APIRouter(prefix="/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(TEACHER|STUDENT|ADMIN)$")


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a new user (used by the admin UI when adding a teacher)."""
    email = payload.email.strip().lower()

    exists = (await db.execute(
        select(User).where(User.email == email)
    )).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "A user with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=UserRole(payload.role),
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    role = UserRole(request.role)
    identifier = request.identifier.strip()
    password = request.password.strip()

    if role == UserRole.STUDENT:
        query = select(User).where(
            User.enrollment_number.in_(
                [identifier, identifier.upper(), identifier.lower()]
            ),
            User.role == UserRole.STUDENT,
        )
    else:
        query = select(User).where(
            User.email == identifier.lower(),
            User.role == role,
        )

    user = (await db.execute(query)).scalar_one_or_none()

    invalid = HTTPException(401, "Invalid login credentials.")
    if user is None:
        raise invalid
    if not user.is_active:
        raise invalid
    if not verify_password(password, user.hashed_password):
        raise invalid

    return TokenResponse(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=create_refresh_token(user.id, user.role.value),
        expires_in=1800,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    request: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    payload = decode_token(request.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(401, "A refresh token is required.")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(401, "Invalid refresh token.")
    user = await db.get(User, user_id)
    if (user is None or not user.is_active
            or payload.get("role") != user.role.value):
        raise HTTPException(401, "Account is unavailable.")
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=create_refresh_token(user.id, user.role.value),
        expires_in=1800,
    )


@router.get("/me", response_model=UserResponse)
async def get_my_profile(
    current_user: Annotated[User, Depends(get_current_user)],
):
    return current_user


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    current_user: Annotated[User, Depends(get_current_user)],
):
    return LogoutResponse(
        message="Logout successful. Please discard your tokens."
    )