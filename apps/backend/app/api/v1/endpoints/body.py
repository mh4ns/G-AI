from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import BodyMeasurement, User
from app.schemas.body import BodyMeasurementCreateRequest, BodyMeasurementResponse
from app.services import daily_metrics, quiz as quiz_service
from app.services.body_fat import calculate_us_navy_body_fat

router = APIRouter(prefix="/body", tags=["Body Composition"])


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
            bf = calculate_us_navy_body_fat(
                gender=gender,
                height_cm=height_cm,
                neck_cm=payload.neck_cm,
                waist_cm=payload.waist_cm,
                hip_cm=payload.hip_cm,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        body_fat_pct = bf.body_fat_pct
        body_fat_category = bf.category

    row = BodyMeasurement(
        user_id=user.id,
        weight_kg=payload.weight_kg,
        neck_cm=payload.neck_cm,
        waist_cm=payload.waist_cm,
        hip_cm=payload.hip_cm,
        body_fat_pct=body_fat_pct,
        body_fat_category=body_fat_category,
        local_date=payload.local_date or daily_metrics.local_today(user.timezone),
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
