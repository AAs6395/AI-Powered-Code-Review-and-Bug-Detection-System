"""Authentication routes: register, login, profile, and preferences."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import User
from app.schemas.schemas import (
    AuthTokenResponse,
    UserLoginRequest,
    UserPreferencesUpdate,
    UserRegisterRequest,
    UserResponse,
)
from app.security.audit import record_audit_event
from app.security.crypto import create_access_token, hash_password, verify_password
from app.security.deps import get_current_user
from app.security.rate_limiter import enforce_rate_limit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Register a new developer account and return a JWT access token."""
    existing_email = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    existing_username = db.query(User).filter(User.username == payload.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This username is already taken",
        )

    user = User(
        email=payload.email.lower(),
        username=payload.username,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role="developer",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(str(user.id), {"username": user.username, "role": user.role})
    record_audit_event(
        db,
        action="user.register",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate an existing user with email and password."""
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    token = create_access_token(str(user.id), {"username": user.username, "role": user.role})
    record_audit_event(
        db,
        action="user.login",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def update_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update user display name or theme preferences."""
    if payload.full_name is not None:
        current_user.full_name = payload.full_name
    if payload.dark_mode is not None:
        current_user.dark_mode = payload.dark_mode
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)
