from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class BodyMeasurementCreateRequest(BaseModel):
    weight_kg: float = Field(..., gt=20.0, lt=400.0)
    neck_cm: Optional[float] = Field(None, gt=15.0, lt=80.0)
    waist_cm: Optional[float] = Field(None, gt=35.0, lt=220.0)
    hip_cm: Optional[float] = Field(None, gt=45.0, lt=240.0)
    height_cm: Optional[float] = Field(None, ge=100.0, le=250.0)
    gender: Optional[Literal["female", "male"]] = None
    local_date: Optional[date] = None
    notes: Optional[str] = Field(None, max_length=500)


class BodyMeasurementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    weight_kg: float
    neck_cm: Optional[float] = None
    waist_cm: Optional[float] = None
    hip_cm: Optional[float] = None
    body_fat_pct: Optional[float] = None
    body_fat_category: Optional[Literal["essential", "athlete", "fitness", "average", "obese"]] = None
    local_date: date
    measured_at: datetime
    notes: Optional[str] = None


ProgressPhotoAngle = Literal["front", "side", "back"]


class ProgressPhotoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    angle: ProgressPhotoAngle
    mime_type: str
    byte_size: int
    local_date: date
    taken_at: datetime
    image_url: str
