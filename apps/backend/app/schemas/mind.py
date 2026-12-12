from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

TriggerMood = Literal["stress", "craving", "fatigue", "anxiety", "neutral"]


class CbtSuggestedAction(BaseModel):
    type: Literal["breathwork", "water"]
    label: str
    payload: str


class CbtMessageResponse(BaseModel):
    id: int
    session_id: int
    role: Literal["user", "assistant", "system"]
    content: str
    suggested_actions: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class CbtSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    trigger_mood: Optional[TriggerMood] = None
    started_at: datetime
    last_message_at: datetime


class CbtSessionDetailResponse(BaseModel):
    session: CbtSessionResponse
    messages: List[CbtMessageResponse]


class CbtChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[int] = Field(None, ge=1)
    trigger_mood: Optional[TriggerMood] = None


class CbtChatResponse(BaseModel):
    session: CbtSessionResponse
    user_message: CbtMessageResponse
    assistant_message: CbtMessageResponse
