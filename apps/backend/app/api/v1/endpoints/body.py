import hashlib
import logging
from datetime import date, datetime, timezone
from typing import Awaitable, List, Optional, TypeVar
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import BodyMeasurement, ProgressPhoto, User
from app.schemas.body import (
    BodyMeasurementCreateRequest,
    BodyMeasurementResponse,
    ProgressPhotoAngle,
    ProgressPhotoPublicResponse,
)
from app.services import daily_metrics, quiz as quiz_service
from app.services.body_metrics import calculate_us_navy_body_fat
from app.services.prediction_storage import InvalidImageError, MAX_IMAGE_BYTES
from app.services.progress_photo_storage import get_progress_photo_storage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/body", tags=["Body Composition"])
_T = TypeVar("_T")


async def _call_storage(coro: Awaitable[_T]) -> _T:
    try:
        return await coro
    except httpx.HTTPError as exc:
        logger.warning("Progress photo storage upstream failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Private photo storage is temporarily unavailable.",
        ) from exc


def _local_date_for(ts: datetime, tz_name: str) -> date:
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    aware = ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    return aware.astimezone(tz).date()


@router.get("/measurements", response_model=List[BodyMeasurementResponse])
async def list_measurements(
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Returns the signed-in user's body measurements, newest first."""
    stmt = (
        select(BodyMeasurement)
        .where(BodyMeasurement.user_id == user.id)
        .order_by(BodyMeasurement.measured_at.desc(), BodyMeasurement.id.desc())
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())


@router.post("/measurements", response_model=BodyMeasurementResponse, status_code=status.HTTP_201_CREATED)
async def create_measurement(
    payload: BodyMeasurementCreateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Logs a body measurement and computes US Navy body-fat % when tape inputs are provided."""
    body_fat_pct = None
    body_fat_category = None

    has_tape_inputs = any(v is not None for v in (payload.neck_cm, payload.waist_cm, payload.hip_cm))
    if has_tape_inputs:
        height_cm = payload.height_cm
        gender = payload.gender
        if height_cm is None or gender is None:
            latest = await quiz_service.get_latest_assessment(db, user.id)
            if latest is not None:
                height_cm = height_cm if height_cm is not None else latest.height_cm
                if gender is None and latest.gender in ("female", "male"):
                    gender = latest.gender

        if height_cm is None or gender is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Height and gender are required to compute US Navy body fat (complete onboarding quiz or supply height_cm and gender).",
            )
        if payload.neck_cm is None or payload.waist_cm is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Both neck_cm and waist_cm are required to compute US Navy body fat.",
            )
        try:
            body_fat_pct, body_fat_category = calculate_us_navy_body_fat(
                gender=gender,
                height_cm=height_cm,
                neck_cm=payload.neck_cm,
                waist_cm=payload.waist_cm,
                hip_cm=payload.hip_cm,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    measured_at = payload.measured_at or datetime.now(timezone.utc)
    resolved_local_date = (
        payload.local_date
        if payload.local_date is not None
        else (_local_date_for(measured_at, user.timezone) if payload.measured_at else daily_metrics.local_today(user.timezone))
    )

    row = BodyMeasurement(
        user_id=user.id,
        weight_kg=payload.weight_kg,
        neck_cm=payload.neck_cm,
        waist_cm=payload.waist_cm,
        hip_cm=payload.hip_cm,
        body_fat_pct=body_fat_pct,
        body_fat_category=body_fat_category,
        local_date=resolved_local_date,
        measured_at=measured_at,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/measurements/{measurement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_measurement(
    measurement_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Deletes a body measurement owned by the current user (404 otherwise)."""
    row = await db.scalar(
        select(BodyMeasurement).where(
            BodyMeasurement.id == measurement_id,
            BodyMeasurement.user_id == user.id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Measurement not found")
    await db.delete(row)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _to_photo_response(photo: ProgressPhoto) -> ProgressPhotoPublicResponse:
    return ProgressPhotoPublicResponse(
        id=photo.id,
        angle=photo.angle,  # type: ignore[arg-type]
        mime_type=photo.mime_type,  # type: ignore[arg-type]
        byte_size=photo.byte_size,
        local_date=photo.local_date,
        taken_at=photo.taken_at,
        image_url=f"/api/v1/body/progress-photos/{photo.id}/image",
    )


async def _read_bounded_upload(upload: UploadFile) -> bytes:
    buf = bytearray()
    chunk_size = 64 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Image payload exceeds 10MB limit.",
            )
    return bytes(buf)


@router.get("/progress-photos", response_model=List[ProgressPhotoPublicResponse])
async def list_progress_photos(
    angle: Optional[ProgressPhotoAngle] = Query(default=None),
    limit: int = Query(60, ge=1, le=120),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lists the signed-in user's progress photos, optionally filtered by angle."""
    stmt = select(ProgressPhoto).where(ProgressPhoto.user_id == user.id)
    if angle is not None:
        stmt = stmt.where(ProgressPhoto.angle == angle)
    stmt = stmt.order_by(ProgressPhoto.taken_at.desc(), ProgressPhoto.id.desc()).limit(limit)
    rows = list((await db.scalars(stmt)).all())
    return [_to_photo_response(row) for row in rows]


@router.post("/progress-photos", response_model=ProgressPhotoPublicResponse, status_code=status.HTTP_201_CREATED)
async def upload_progress_photo(
    request: Request,
    angle: ProgressPhotoAngle = Form(...),
    local_date: Optional[date] = Form(default=None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Uploads a private progress photo (PNG/JPEG/WebP, <= 10MB, EXIF-stripped) for one of 3 angles."""
    raw_cl = request.headers.get("content-length")
    if raw_cl and raw_cl.isdigit() and int(raw_cl) > MAX_IMAGE_BYTES + 256 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Image payload exceeds 10MB limit.",
        )

    data = await _read_bounded_upload(file)
    storage = get_progress_photo_storage()
    try:
        storage_path, mime, sanitized = await _call_storage(storage.save_photo(user.id, data))
    except InvalidImageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    photo = ProgressPhoto(
        user_id=user.id,
        angle=angle,
        storage_bucket=storage.bucket,
        storage_path=storage_path,
        mime_type=mime,
        byte_size=len(sanitized),
        sha256=hashlib.sha256(sanitized).hexdigest(),
        local_date=local_date or daily_metrics.local_today(user.timezone),
    )
    db.add(photo)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        try:
            await storage.delete_photo(user.id, storage_path)
        except Exception:
            logger.warning("Failed to clean up orphaned progress photo object after DB error.")
        raise
    await db.refresh(photo)
    return _to_photo_response(photo)


@router.get("/progress-photos/{photo_id}/image")
async def get_progress_photo_image(
    photo_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Streams a private progress photo owned by the current user (404 otherwise)."""
    photo = await db.scalar(
        select(ProgressPhoto).where(ProgressPhoto.id == photo_id, ProgressPhoto.user_id == user.id)
    )
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress photo not found")

    storage = get_progress_photo_storage()
    result = await _call_storage(storage.read_photo(user.id, photo.storage_path))
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress photo asset missing")
    data, mime = result
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/progress-photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_progress_photo(
    photo_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Deletes a progress photo and its private storage object (404 if not owned)."""
    photo = await db.scalar(
        select(ProgressPhoto).where(ProgressPhoto.id == photo_id, ProgressPhoto.user_id == user.id)
    )
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress photo not found")

    storage = get_progress_photo_storage()
    await _call_storage(storage.delete_photo(user.id, photo.storage_path))
    await db.delete(photo)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
