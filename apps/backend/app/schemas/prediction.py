from typing import Literal, Optional

from pydantic import BaseModel, Field


class PredictionProgressSchema(BaseModel):
    current: int = Field(ge=0, le=3)
    total: int = Field(default=3, ge=1, le=3)
    percent: int = Field(ge=0, le=100)
    stageMessage: str = Field(max_length=200)


class PredictionErrorSchema(BaseModel):
    code: str = Field(max_length=64)
    message: str = Field(max_length=500)
    isSafetyFilter: bool = False


class PredictionJobCreateRequest(BaseModel):
    cacheKey: str = Field(pattern=r"^[a-f0-9]{64}$")
    detectedGender: Literal["male", "female", "uncertain"] = "uncertain"
    genderMismatchWarning: Optional[str] = Field(default=None, max_length=500)


class PredictionJobUpdateRequest(BaseModel):
    status: Optional[Literal["queued", "running", "done", "failed"]] = None
    progress: Optional[PredictionProgressSchema] = None
    detectedGender: Optional[Literal["male", "female", "uncertain"]] = None
    genderMismatchWarning: Optional[str] = Field(default=None, max_length=500)
    completedDays: Optional[list[Literal[7, 14, 28]]] = Field(default=None, max_length=3)
    error: Optional[PredictionErrorSchema] = None


class PredictionJobResponse(BaseModel):
    jobId: str
    cacheKey: str
    status: Literal["queued", "running", "done", "failed"]
    progress: PredictionProgressSchema
    detectedGender: Literal["male", "female", "uncertain"]
    genderMismatchWarning: Optional[str] = None
    completedDays: list[int]
    completedMilestones: dict[str, str]
    error: Optional[PredictionErrorSchema] = None
    cached: bool
    updatedAt: int
