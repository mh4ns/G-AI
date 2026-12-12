from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models import CbtMessage, CbtSession, User
from app.schemas.mind import (
    CbtChatRequest,
    CbtChatResponse,
    CbtMessageResponse,
    CbtSessionDetailResponse,
    CbtSessionResponse,
)
from app.services import daily_metrics, login_throttle
from app.services.cbt_crypto import (
    cbt_message_aad,
    decrypt_cbt_content,
    encrypt_cbt_content,
    resolve_cbt_key_b64,
    resolve_cbt_keyring,
)
from app.services.mind_cbt import generate_cbt_reply

router = APIRouter(prefix="/mind", tags=["Mind & CBT"])

_MOOD_TITLES = {
    "stress": "Căng thẳng",
    "craving": "Cơn thèm ăn",
    "fatigue": "Mệt mỏi",
    "anxiety": "Lo âu",
    "neutral": "Chia sẻ",
}


def _session_title_for(trigger_mood: str | None, tz_name: str) -> str:
    label = _MOOD_TITLES.get(trigger_mood or "neutral", "Phiên chia sẻ")
    today = daily_metrics.local_today(tz_name)
    return f"{label} · {today.strftime('%d/%m')}"


def _decrypt_message(row: CbtMessage, keyring: dict[int, str]) -> CbtMessageResponse:
    try:
        plaintext = decrypt_cbt_content(
            row.content_ciphertext,
            keyring,
            row.key_version,
            aad=cbt_message_aad(
                user_id=row.user_id,
                session_id=row.session_id,
                role=row.role,
                key_version=row.key_version,
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to decrypt CBT message with configured keyring.",
        ) from exc
    return CbtMessageResponse(
        id=row.id,
        session_id=row.session_id,
        role=row.role,
        content=plaintext,
        suggested_actions=list(row.suggested_actions or []),
        created_at=row.created_at,
    )


@router.get("/sessions", response_model=List[CbtSessionResponse])
async def list_cbt_sessions(
    limit: int = Query(30, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lists the signed-in user's CBT chat sessions, most recently active first."""
    stmt = (
        select(CbtSession)
        .where(CbtSession.user_id == user.id)
        .order_by(CbtSession.last_message_at.desc(), CbtSession.id.desc())
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())


@router.get("/sessions/{session_id}", response_model=CbtSessionDetailResponse)
async def get_cbt_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Returns one CBT session and its decrypted messages (404 if not owned)."""
    session = await db.scalar(
        select(CbtSession).where(CbtSession.id == session_id, CbtSession.user_id == user.id)
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CBT session not found")

    stmt = (
        select(CbtMessage)
        .where(CbtMessage.session_id == session.id, CbtMessage.user_id == user.id)
        .order_by(CbtMessage.created_at.asc(), CbtMessage.id.asc())
    )
    rows = list((await db.scalars(stmt)).all())
    keyring = resolve_cbt_keyring()
    return CbtSessionDetailResponse(
        session=CbtSessionResponse.model_validate(session),
        messages=[_decrypt_message(row, keyring) for row in rows],
    )


@router.post(
    "/chat",
    response_model=CbtChatResponse,
    status_code=status.HTTP_201_CREATED,
    responses={429: {"description": "Rate limited; see Retry-After"}},
)
async def send_cbt_message(
    payload: CbtChatRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Stores an encrypted CBT message and returns an empathetic AI/fallback response."""
    cleaned = payload.message.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Message cannot be blank.",
        )

    keys = login_throttle.mind_chat_keys(user.id)
    retry_after = await login_throttle.retry_after_seconds(db, keys)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many CBT chat requests. Please pause and take a breath.",
            headers={"Retry-After": str(retry_after)},
        )

    await login_throttle.record_attempt(
        db, keys, window_seconds=settings.MIND_CHAT_WINDOW_SECONDS
    )

    now = datetime.now(timezone.utc)
    if payload.session_id is not None:
        session = await db.scalar(
            select(CbtSession).where(
                CbtSession.id == payload.session_id,
                CbtSession.user_id == user.id,
            )
        )
        if session is None:
            await db.commit()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CBT session not found")
        if payload.trigger_mood is not None:
            session.trigger_mood = payload.trigger_mood
    else:
        session = CbtSession(
            user_id=user.id,
            title=_session_title_for(payload.trigger_mood, user.timezone),
            trigger_mood=payload.trigger_mood,
            started_at=now,
            last_message_at=now,
        )
        db.add(session)
        await db.flush()

    # Load recent messages for conversational context (bounded)
    prev_rows = list(
        (
            await db.scalars(
                select(CbtMessage)
                .where(CbtMessage.session_id == session.id, CbtMessage.user_id == user.id)
                .order_by(CbtMessage.created_at.desc(), CbtMessage.id.desc())
                .limit(8)
            )
        ).all()
    )
    keyring = resolve_cbt_keyring()
    key_ver = settings.CBT_ENCRYPTION_KEY_VERSION
    key_b64 = resolve_cbt_key_b64()
    history = [
        {
            "role": r.role,
            "content": _decrypt_message(r, keyring).content,
        }
        for r in reversed(prev_rows)
    ]
    history.append({"role": "user", "content": cleaned})

    user_aad = cbt_message_aad(
        user_id=user.id, session_id=session.id, role="user", key_version=key_ver
    )
    user_blob, user_kv = encrypt_cbt_content(cleaned, key_b64, key_ver, aad=user_aad)
    user_msg = CbtMessage(
        session_id=session.id,
        user_id=user.id,
        role="user",
        content_ciphertext=user_blob,
        key_version=user_kv,
        suggested_actions=[],
    )
    db.add(user_msg)

    reply = await generate_cbt_reply(
        history=history,
        trigger_mood=session.trigger_mood,
        allow_cloud_ai=payload.allow_cloud_ai,
    )
    asst_aad = cbt_message_aad(
        user_id=user.id, session_id=session.id, role="assistant", key_version=key_ver
    )
    asst_blob, asst_kv = encrypt_cbt_content(reply.content, key_b64, key_ver, aad=asst_aad)
    assistant_msg = CbtMessage(
        session_id=session.id,
        user_id=user.id,
        role="assistant",
        content_ciphertext=asst_blob,
        key_version=asst_kv,
        suggested_actions=reply.suggested_actions,
    )
    db.add(assistant_msg)
    session.last_message_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(session)
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)

    return CbtChatResponse(
        session=CbtSessionResponse.model_validate(session),
        user_message=_decrypt_message(user_msg, keyring),
        assistant_message=_decrypt_message(assistant_msg, keyring),
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cbt_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Deletes a CBT session and its encrypted messages (404 if not owned)."""
    session = await db.scalar(
        select(CbtSession).where(CbtSession.id == session_id, CbtSession.user_id == user.id)
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CBT session not found")
    await db.delete(session)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
