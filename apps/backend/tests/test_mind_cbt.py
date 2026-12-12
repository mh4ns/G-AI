import base64
import os

import pytest
from cryptography.exceptions import InvalidTag
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_maker
from app.models import CbtMessage
from app.services.cbt_crypto import decrypt_cbt_content, encrypt_cbt_content


def test_cbt_crypto_roundtrip_and_aad_tamper_detection(monkeypatch):
    key_b64 = base64.b64encode(os.urandom(32)).decode("ascii")
    monkeypatch.setattr(settings, "CBT_ENCRYPTION_KEY", key_b64)

    secret_text = "Hôm nay mình rất căng thẳng và muốn ăn đồ ngọt lúc 11 giờ đêm."
    blob = encrypt_cbt_content(secret_text, user_id=10, session_id=5, key_version=1)
    assert secret_text.encode("utf-8") not in blob

    recovered = decrypt_cbt_content(blob, user_id=10, session_id=5, key_version=1)
    assert recovered == secret_text

    # Wrong user_id or session_id in AAD must fail authentication
    with pytest.raises(InvalidTag):
        decrypt_cbt_content(blob, user_id=11, session_id=5, key_version=1)
    with pytest.raises(InvalidTag):
        decrypt_cbt_content(blob, user_id=10, session_id=6, key_version=1)


def test_cbt_crypto_fails_closed_in_production_without_key(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "CBT_ENCRYPTION_KEY", None)
    with pytest.raises(RuntimeError, match="CBT_ENCRYPTION_KEY"):
        encrypt_cbt_content("hello", user_id=1, session_id=1, key_version=1)


async def _register(client, email: str):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Mind Tester"},
    )
    assert res.status_code == 201


@pytest.mark.asyncio
async def test_mind_chat_encrypts_at_rest_isolates_users_and_rate_limits(client, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)

    # Unauthenticated -> 401
    assert (await client.get("/api/v1/mind/sessions")).status_code == 401
    assert (await client.post("/api/v1/mind/chat", json={"message": "hi"})).status_code == 401

    await _register(client, "mind-u1@example.com")

    # Blank message -> 422
    blank = await client.post("/api/v1/mind/chat", json={"message": "   "})
    assert blank.status_code == 422

    # First chat message creates session and returns fallback CBT reply + actions
    plain_note = "Mình đang rất thèm trà sữa vì áp lực deadline"
    res = await client.post(
        "/api/v1/mind/chat",
        json={"message": plain_note, "trigger_mood": "craving"},
    )
    assert res.status_code == 201
    body = res.json()
    session_id = body["session"]["id"]
    assert body["user_message"]["content"] == plain_note
    assert len(body["assistant_message"]["content"]) > 20
    assert len(body["assistant_message"]["suggested_actions"]) >= 1

    # Verify database stores ciphertext, never plaintext
    async with async_session_maker() as db:
        rows = list((await db.scalars(select(CbtMessage).where(CbtMessage.session_id == session_id))).all())
        assert len(rows) == 2
        for row in rows:
            assert plain_note.encode("utf-8") not in row.content_ciphertext

    # Continue same session
    res2 = await client.post(
        "/api/v1/mind/chat",
        json={"session_id": session_id, "message": "Mình đã uống một ly nước và thấy đỡ hơn"},
    )
    assert res2.status_code == 201
    assert res2.json()["session"]["id"] == session_id

    # Fetch detail returns 4 decrypted messages
    detail = await client.get(f"/api/v1/mind/sessions/{session_id}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 4

    # Cross-user isolation -> 404 on get, chat into session, and delete
    await client.post("/api/v1/auth/logout")
    await _register(client, "mind-u2@example.com")
    assert (await client.get("/api/v1/mind/sessions")).json() == []
    assert (await client.get(f"/api/v1/mind/sessions/{session_id}")).status_code == 404
    assert (
        await client.post("/api/v1/mind/chat", json={"session_id": session_id, "message": "peek"})
    ).status_code == 404
    assert (await client.delete(f"/api/v1/mind/sessions/{session_id}")).status_code == 404

    # Rate limit enforcement on a fresh user (2 allowed, 3rd returns 429)
    await client.post("/api/v1/auth/logout")
    await _register(client, "mind-u3@example.com")
    monkeypatch.setattr(settings, "MIND_CHAT_MAX_REQUESTS_PER_USER", 2)
    assert (await client.post("/api/v1/mind/chat", json={"message": "msg 1"})).status_code == 201
    assert (await client.post("/api/v1/mind/chat", json={"message": "msg 2"})).status_code == 201
    limited = await client.post("/api/v1/mind/chat", json={"message": "msg 3"})
    assert limited.status_code == 429
    assert "retry-after" in limited.headers
