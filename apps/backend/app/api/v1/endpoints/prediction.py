"""Durable Digital Twin prediction job & private image endpoints (ADR-0002, ADR-0004)."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models import PredictionJob, User
from app.schemas.prediction import (
    PredictionErrorSchema,
    PredictionJobCreateRequest,
    PredictionJobResponse,
    PredictionJobUpdateRequest,
    PredictionProgressSchema,
)
from app.services import login_throttle
from app.services.prediction_storage import (
    InvalidImageError,
    MILESTONE_DAYS,
    get_prediction_storage,
    is_milestone_day,
    is_valid_cache_key,
)

router = APIRouter(prefix="/prediction", tags=["Digital Twin Prediction"])


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _is_expired(job: PredictionJob) -> bool:
    now = datetime.now(timezone.utc)
    return now - _aware(job.updated_at) > timedelta(seconds=settings.PREDICTION_JOB_TTL_SECONDS)


def _serialize_job(job: PredictionJob) -> PredictionJobResponse:
    completed_days = [d for d in (job.completed_days or []) if d in MILESTONE_DAYS]
    completed_milestones = {
        str(day): f"{settings.API_V1_STR}/prediction/images/{job.cache_key}/{day}"
        for day in MILESTONE_DAYS
        if day in completed_days
    }
    error = (
        PredictionErrorSchema(
            code=job.error_code or "GENERATION_ERROR",
            message=job.error_message or "",
            isSafetyFilter=bool(job.error_is_safety_filter),
        )
        if (job.error_code or job.error_message)
        else None
    )
    return PredictionJobResponse(
        jobId=job.job_id,
        cacheKey=job.cache_key,
        status=job.status,
        progress=PredictionProgressSchema(
            current=job.progress_current,
            total=job.progress_total,
            percent=job.progress_percent,
            stageMessage=job.stage_message,
        ),
        detectedGender=job.detected_gender,
        genderMismatchWarning=job.gender_mismatch_warning,
        completedDays=completed_days,
        completedMilestones=completed_milestones,
        error=error,
        cached=job.cached,
        updatedAt=int(_aware(job.updated_at).timestamp() * 1000),
    )


async def _get_owned_job(db: AsyncSession, job_id: str, user_id: int) -> PredictionJob:
    job = await db.scalar(
        select(PredictionJob).where(PredictionJob.job_id == job_id, PredictionJob.user_id == user_id)
    )
    if job is None or _is_expired(job):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prediction job not found")
    return job


@router.post("/jobs", response_model=PredictionJobResponse, status_code=status.HTTP_201_CREATED)
async def create_prediction_job(
    payload: PredictionJobCreateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    storage = get_prediction_storage()
    is_cached = await storage.has_all_milestones(user.id, payload.cacheKey)
    now = datetime.now(timezone.utc)

    if not is_cached:
        keys = login_throttle.prediction_keys(user.id)
        retry_after = await login_throttle.retry_after_seconds(db, keys)
        if retry_after:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many prediction requests. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        await login_throttle.record_attempt(db, keys, window_seconds=settings.PREDICTION_WINDOW_SECONDS)

    if is_cached:
        job = PredictionJob(
            job_id=f"job_{uuid.uuid4()}",
            user_id=user.id,
            cache_key=payload.cacheKey,
            status="done",
            progress_current=3,
            progress_total=3,
            progress_percent=100,
            stage_message="Kết quả đã sẵn sàng từ bộ nhớ đệm.",
            detected_gender=payload.detectedGender,
            gender_mismatch_warning=payload.genderMismatchWarning,
            completed_days=list(MILESTONE_DAYS),
            cached=True,
            created_at=now,
            updated_at=now,
        )
    else:
        job = PredictionJob(
            job_id=f"job_{uuid.uuid4()}",
            user_id=user.id,
            cache_key=payload.cacheKey,
            status="queued",
            progress_current=0,
            progress_total=3,
            progress_percent=0,
            stage_message="Đang xếp hàng khởi tạo...",
            detected_gender=payload.detectedGender,
            gender_mismatch_warning=payload.genderMismatchWarning,
            completed_days=[],
            cached=False,
            created_at=now,
            updated_at=now,
        )

    db.add(job)
    await db.commit()
    await db.refresh(job)
    return _serialize_job(job)


@router.get("/jobs/{job_id}", response_model=PredictionJobResponse)
async def get_prediction_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = await _get_owned_job(db, job_id, user.id)
    return _serialize_job(job)


@router.patch("/jobs/{job_id}", response_model=PredictionJobResponse)
async def update_prediction_job(
    job_id: str,
    payload: PredictionJobUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = await _get_owned_job(db, job_id, user.id)
    if payload.status is not None:
        job.status = payload.status
    if payload.progress is not None:
        job.progress_current = payload.progress.current
        job.progress_total = payload.progress.total
        job.progress_percent = payload.progress.percent
        job.stage_message = payload.progress.stageMessage
    if payload.detectedGender is not None:
        job.detected_gender = payload.detectedGender
    if "genderMismatchWarning" in payload.model_fields_set:
        job.gender_mismatch_warning = payload.genderMismatchWarning
    if payload.completedDays is not None:
        job.completed_days = list(payload.completedDays)
    if "error" in payload.model_fields_set:
        if payload.error is None:
            job.error_code = None
            job.error_message = None
            job.error_is_safety_filter = False
        else:
            job.error_code = payload.error.code
            job.error_message = payload.error.message
            job.error_is_safety_filter = bool(payload.error.isSafetyFilter)
    job.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(job)
    return _serialize_job(job)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prediction_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = await _get_owned_job(db, job_id, user.id)
    storage = get_prediction_storage()
    await storage.delete_milestones(user.id, job.cache_key)
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/images/{cache_key}/{day}", status_code=status.HTTP_204_NO_CONTENT)
async def upload_prediction_image(
    cache_key: str,
    day: int,
    request: Request,
    user: User = Depends(get_current_user),
):
    if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid cache key or day")
    body = await request.body()
    storage = get_prediction_storage()
    try:
        await storage.save_milestone(user.id, cache_key, day, body)
    except InvalidImageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/images/{cache_key}/{day}")
async def get_prediction_image(
    cache_key: str,
    day: int,
    user: User = Depends(get_current_user),
):
    if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    storage = get_prediction_storage()
    result = await storage.read_milestone(user.id, cache_key, day)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")
    data, mime = result
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
