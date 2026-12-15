import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user, get_optional_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    hash_password,
    hash_password_async,
    verify_password_async,
)
from app.models import PasswordResetToken, User
from app.schemas.user import (
    MessageResponse,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    Token,
    UserCreate,
    UserLogin,
    UserProfileUpdate,
    UserResponse,
)
from app.services import login_throttle

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _redact_email(email: str) -> str:
    local, _, domain = email.partition("@")
    prefix = local[:1] if local else ""
    return f"{prefix}***@{domain}" if domain else "***"


def dispatch_password_reset_token(email: str, raw_token: str, expires_at: datetime) -> None:
    """Hook for sending password reset tokens via email provider."""
    del raw_token  # Never log plaintext reset tokens.
    if settings.ENVIRONMENT == "development":
        logger.info(
            "Password reset token issued for %s (expires %s); email delivery not configured.",
            _redact_email(email),
            expires_at.isoformat(),
        )
    elif settings.ENVIRONMENT == "production":
        logger.warning(
            "Password reset requested in production for %s, but no email provider is configured.",
            _redact_email(email),
        )

# Verifying against a throwaway hash when the email is unknown keeps response
# time roughly constant, so login timing doesn't reveal which emails exist.
_DUMMY_HASH = hash_password("timing-equalizer-not-a-real-password")

_TOO_MANY = "Too many failed attempts. Try again later."


def _issue_session(response: Response, user: User) -> Token:
    token = create_access_token(user.id, user.token_version)
    max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return Token(access_token=token, expires_in=max_age, user=UserResponse.model_validate(user))


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.AUTH_COOKIE_NAME, path="/", httponly=True, secure=settings.AUTH_COOKIE_SECURE, samesite="lax"
    )


async def _commit_ignoring_races(db: AsyncSession) -> None:
    # Two simultaneous first failures for one key both try to insert it; losing one count is fine.
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=_TOO_MANY, headers={"Retry-After": str(retry_after)}
    )


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, response: Response, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower()
    existing = await db.scalar(select(User.id).where(func.lower(User.email) == email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=await hash_password_async(payload.password),
        timezone=payload.timezone,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")
    await db.refresh(user)
    return _issue_session(response, user)


@router.post(
    "/login",
    response_model=Token,
    responses={401: {"description": "Wrong email or password"}, 429: {"description": "Throttled; see Retry-After"}},
)
async def login(payload: UserLogin, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower()
    keys = login_throttle.login_keys(email, client_ip(request))
    retry_after = await login_throttle.retry_after_seconds(db, keys)
    if retry_after:
        # Checked before the password, so a locked key gives no signal about guesses.
        raise _too_many(retry_after)

    user = await db.scalar(select(User).where(func.lower(User.email) == email))
    password_ok = await verify_password_async(payload.password, user.hashed_password if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        await login_throttle.record_failure(db, keys)
        await _commit_ignoring_races(db)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    await login_throttle.clear(db, keys[0])
    await db.commit()
    return _issue_session(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, db: AsyncSession = Depends(get_db), user: User | None = Depends(get_optional_user)):
    """Ends the session on every device: all tokens issued to this user so far stop working."""
    if user is not None:
        user.token_version += 1
        await db.commit()
    _clear_cookie(response)


@router.post(
    "/password",
    response_model=Token,
    responses={400: {"description": "Current password is wrong"}, 429: {"description": "Throttled; see Retry-After"}},
)
async def change_password(
    payload: PasswordChange,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Changes the password, signs out every other session and returns a fresh session for this one.
    """
    keys = login_throttle.password_change_keys(user.id)
    retry_after = await login_throttle.retry_after_seconds(db, keys)
    if retry_after:
        raise _too_many(retry_after)
    if not await verify_password_async(payload.current_password, user.hashed_password):
        await login_throttle.record_failure(db, keys)
        await _commit_ignoring_races(db)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must differ from the current one")

    user.hashed_password = await hash_password_async(payload.new_password)
    user.token_version += 1
    await login_throttle.clear(db, keys[0])
    await db.commit()
    await db.refresh(user)
    return _issue_session(response, user)


@router.post(
    "/password-reset/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={429: {"description": "Throttled; see Retry-After"}},
)
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Issues a single-use password reset token if the email belongs to an active account."""
    email = payload.email.lower()
    keys = login_throttle.password_reset_keys(email, client_ip(request))
    retry_after = await login_throttle.retry_after_seconds(db, keys)
    if retry_after:
        raise _too_many(retry_after)

    await login_throttle.record_attempt(db, keys, window_seconds=settings.LOGIN_WINDOW_SECONDS)
    await _commit_ignoring_races(db)

    user = await db.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None and user.is_active:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        raw_token = secrets.token_urlsafe(32)
        await db.execute(
            delete(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
        )
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_hash_reset_token(raw_token),
                expires_at=expires_at,
            )
        )
        await db.commit()
        dispatch_password_reset_token(user.email, raw_token, expires_at)

    return MessageResponse(
        message="If an account exists for that email, a password reset link has been issued."
    )


@router.post(
    "/password-reset/confirm",
    response_model=MessageResponse,
    responses={400: {"description": "Invalid or expired reset token"}, 429: {"description": "Throttled; see Retry-After"}},
)
async def confirm_password_reset(
    payload: PasswordResetConfirm,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Consumes a valid reset token atomically, updates the password, and revokes all active sessions."""
    keys = login_throttle.password_reset_confirm_keys(client_ip(request))
    retry_after = await login_throttle.retry_after_seconds(db, keys)
    if retry_after:
        raise _too_many(retry_after)

    async def _fail_invalid() -> HTTPException:
        await login_throttle.record_failure(db, keys)
        await _commit_ignoring_races(db)
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    now = datetime.now(timezone.utc)
    token_hash = _hash_reset_token(payload.token)
    token_row = (
        await db.execute(
            select(PasswordResetToken.user_id, PasswordResetToken.used_at, PasswordResetToken.expires_at).where(
                PasswordResetToken.token_hash == token_hash
            )
        )
    ).first()
    if token_row is None or token_row.used_at is not None:
        raise await _fail_invalid()

    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise await _fail_invalid()

    is_active = await db.scalar(select(User.is_active).where(User.id == token_row.user_id))
    if not is_active:
        raise await _fail_invalid()

    hashed = await hash_password_async(payload.new_password)

    consume_res = await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if consume_res.rowcount != 1:
        await db.rollback()
        raise await _fail_invalid()

    user_res = await db.execute(
        update(User)
        .where(User.id == token_row.user_id, User.is_active.is_(True))
        .values(hashed_password=hashed, token_version=User.token_version + 1)
        .execution_options(synchronize_session=False)
    )
    if user_res.rowcount != 1:
        await db.rollback()
        raise await _fail_invalid()

    await db.commit()
    _clear_cookie(response)
    return MessageResponse(message="Password has been reset. Please sign in with your new password.")


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    payload: UserProfileUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Updates the signed-in user's display name and/or IANA timezone."""
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.timezone is not None:
        user.timezone = payload.timezone
    await db.commit()
    await db.refresh(user)
    return user
