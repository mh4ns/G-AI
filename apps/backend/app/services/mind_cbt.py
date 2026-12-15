"""CBT AI Companion service with Gemini integration and resilient empathetic fallback (UC-5.2)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "Bạn là chuyên gia đồng hành trị liệu hành vi nhận thức (CBT) của ứng dụng sức khỏe G-AI. "
    "Hãy phản hồi ngắn gọn (3–5 câu), ấm áp, không phán xét bằng tiếng Việt để giúp người dùng "
    "nhận diện cảm xúc, tách biệt cơn căng thẳng với hành vi ăn uống theo cảm xúc (stress eating), "
    "và gợi ý 1 bước nhỏ làm được ngay. Không đưa chẩn đoán y khoa."
)


@dataclass(frozen=True)
class CbtReply:
    content: str
    suggested_actions: List[Dict[str, Any]]


def _default_actions_for_mood(trigger_mood: Optional[str]) -> List[Dict[str, Any]]:
    if trigger_mood == "craving":
        return [
            {"type": "water", "label": "Uống 250ml nước lọc", "payload": "250"},
            {"type": "breathwork", "label": "Thở hộp 4-4-4-4 (2 phút)", "payload": "box_4444"},
        ]
    if trigger_mood in ("anxiety", "stress"):
        return [
            {"type": "breathwork", "label": "Thở thư giãn 4-7-8", "payload": "relax_478"},
            {"type": "water", "label": "Uống 250ml nước lọc", "payload": "250"},
        ]
    return [
        {"type": "breathwork", "label": "Thở hộp 4-4-4-4 (2 phút)", "payload": "box_4444"},
        {"type": "water", "label": "Uống 250ml nước lọc", "payload": "250"},
    ]


def _fallback_reply(trigger_mood: Optional[str]) -> CbtReply:
    templates = {
        "craving": (
            "Cảm giác thèm ăn đột ngột thường đạt đỉnh trong 10–15 phút rồi dịu xuống. "
            "Hãy tạm dừng một nhịp để phân biệt giữa cơn đói thể chất và nhu cầu xoa dịu cảm xúc. "
            "Bạn thử uống một ly nước lọc 250ml và hít thở chậm 2 phút trước khi quyết định nhé."
        ),
        "stress": (
            "Căng thẳng kéo dài làm cortisol tăng và khiến cơ thể tìm kiếm năng lượng nhanh. "
            "Bạn đã làm rất tốt khi dừng lại gọi tên cảm xúc này thay vì phản ứng tự động. "
            "Hãy dành 2 phút thở nhịp 4-7-8 để hạ nhịp tim, rồi chọn một việc nhỏ nhất có thể làm ngay."
        ),
        "anxiety": (
            "Khi lo âu, tâm trí thường phóng đại kịch bản xấu nhất. "
            "Hãy thử neo lại hiện tại bằng cảm giác hơi thở vào–ra chậm rãi. "
            "Mình gợi ý 4 chu kỳ thở 4-7-8 ngay bây giờ để hệ thần kinh dịu xuống trước."
        ),
        "fatigue": (
            "Mệt mỏi dễ làm ý chí giảm và tăng cảm giác muốn ăn đồ ngọt để tỉnh táo tạm thời. "
            "Cơ thể bạn có thể đang cần nước, đứng dậy giãn cơ nhẹ hoặc chợp mắt ngắn hơn là nạp thêm đường. "
            "Thử uống 250ml nước và hít thở sâu vài nhịp cùng mình nhé."
        ),
    }
    text = templates.get(
        trigger_mood or "neutral",
        "Cảm ơn bạn đã chia sẻ thật lòng. Nhận diện được suy nghĩ và cảm xúc hiện tại là bước đầu tiên quan trọng nhất trong CBT. "
        "Hãy thử hít thở chậm 2 phút hoặc uống một ly nước lọc để cơ thể lấy lại nhịp cân bằng nhé.",
    )
    return CbtReply(content=text, suggested_actions=_default_actions_for_mood(trigger_mood))


async def generate_cbt_reply(
    *,
    history: List[Dict[str, str]],
    trigger_mood: Optional[str],
    allow_cloud_ai: bool = False,
) -> CbtReply:
    """Calls Gemini only when explicitly opted-in and configured; otherwise serves safe local CBT fallback."""
    actions = _default_actions_for_mood(trigger_mood)
    api_key = settings.GEMINI_API_KEY
    if not allow_cloud_ai or not api_key:
        return _fallback_reply(trigger_mood)

    contents = [
        {
            "role": "model" if msg["role"] == "assistant" else "user",
            "parts": [{"text": msg["content"]}],
        }
        for msg in history[-8:]
    ]
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 320},
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") if isinstance(data, dict) else None
        first = candidates[0] if isinstance(candidates, list) and candidates else None
        content = first.get("content") if isinstance(first, dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        first_part = parts[0] if isinstance(parts, list) and parts else None
        raw_text = first_part.get("text") if isinstance(first_part, dict) else None
        text = raw_text.strip() if isinstance(raw_text, str) else ""
        if not text:
            return _fallback_reply(trigger_mood)
        return CbtReply(content=text, suggested_actions=actions)
    except Exception:
        # Never log plaintext journal contents or API keys; log only safe warning.
        logger.warning("CBT LLM upstream unavailable; serving safe fallback response.")
        return _fallback_reply(trigger_mood)
