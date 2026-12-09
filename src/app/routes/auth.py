from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from jwt.exceptions import InvalidTokenError

from ..core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)
from ..core.database import get_db
from ..crud import auth as auth_crud
from ..crud import password_reset as password_reset_crud
from ..crud.user import get_user_by_email, get_user_by_id
from ..schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    ResetPasswordRequest,
)
from ..schemas.common import SuccessResponse
from ..schemas.token import Token
from ..services.email import frontend_url, send_password_reset_email

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _refresh_token_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
    )


def _get_valid_refresh_token(
    db: Session,
    raw_token: str,
):
    try:
        payload = decode_refresh_token(raw_token)
        user_id = int(payload["sub"])
        jti = payload["jti"]
    except (
        InvalidTokenError,
        KeyError,
        TypeError,
        ValueError,
    ):
        raise _refresh_token_error()

    stored_token = auth_crud.get_refresh_token(
        db,
        raw_token,
    )

    if stored_token is None:
        raise _refresh_token_error()

    if stored_token.jti != jti:
        raise _refresh_token_error()

    if stored_token.revoked_at is not None:
        raise _refresh_token_error()

    expires_at = stored_token.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at <= datetime.now(timezone.utc):
        raise _refresh_token_error()

    user = get_user_by_id(db, user_id)

    if user is None:
        raise _refresh_token_error()

    return stored_token, user


def _login_with_credentials(db: Session, email: str, password: str) -> Token:
    user = auth_crud.auth_login(
        db=db,
        email=email,
        password=password,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    access_token = create_access_token(user.user_id)

    refresh_token, jti, expires_at = create_refresh_token(user.user_id)

    auth_crud.save_refresh_token(
        db=db,
        user_id=user.user_id,
        token=refresh_token,
        jti=jti,
        expires_at=expires_at,
    )

    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post("/login", response_model=Token)
def login(
    credentials: LoginRequest,
    db: Session = Depends(get_db),
) -> Token:
    return _login_with_credentials(db, credentials.email, credentials.password)


@router.post("/token", response_model=Token, include_in_schema=False)
def login_form(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> Token:
    """Form-encoded login used by the Swagger UI "Authorize" dialog (username = email)."""
    return _login_with_credentials(db, form.username, form.password)


@router.post("/refresh", response_model=Token)
def refresh(
    credentials: RefreshRequest,
    db: Session = Depends(get_db),
) -> Token:
    stored_token, user = _get_valid_refresh_token(
        db,
        credentials.refresh_token,
    )

    auth_crud.revoke_refresh_token(
        db,
        stored_token,
    )

    access_token = create_access_token(user.user_id)

    refresh_token, jti, expires_at = create_refresh_token(user.user_id)

    auth_crud.save_refresh_token(
        db=db,
        user_id=user.user_id,
        token=refresh_token,
        jti=jti,
        expires_at=expires_at,
    )

    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post("/logout", response_model=SuccessResponse)
def logout(
    credentials: RefreshRequest,
    db: Session = Depends(get_db),
) -> SuccessResponse:
    stored_token = auth_crud.get_refresh_token(
        db,
        credentials.refresh_token,
    )

    if stored_token is not None:
        auth_crud.revoke_refresh_token(
            db,
            stored_token,
        )

    return SuccessResponse()


@router.post("/forgot-password", response_model=SuccessResponse)
def forgot_password(
    body: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> SuccessResponse:
    """Email a reset link if the account exists.

    The response is the same either way, so it can't be used to find out which
    emails are registered.
    """
    user = get_user_by_email(db, body.email)
    if user is not None:
        raw_token = password_reset_crud.create_reset_token(db, user.user_id)
        if raw_token is not None:  # None: a link was sent less than a minute ago
            background_tasks.add_task(
                send_password_reset_email,
                user.email,
                frontend_url(f"reset-password?token={raw_token}"),
                password_reset_crud.RESET_TOKEN_EXPIRE_MINUTES,
            )
    return SuccessResponse()


@router.post("/reset-password", response_model=SuccessResponse)
def reset_password(
    body: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> SuccessResponse:
    """Set a new password with a token from a reset email, and log out everywhere."""
    reset_token = password_reset_crud.get_usable_reset_token(db, body.token)
    if reset_token is None or not password_reset_crud.reset_password(
        db, reset_token, body.new_password
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link",
        )
    return SuccessResponse()
