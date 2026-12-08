"""Tests for durable Digital Twin prediction jobs, throttling, and private storage."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_maker
from app.models import PredictionJob
from app.services.prediction_storage import MAX_IMAGE_BYTES, SupabasePredictionStorage

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
VALID_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
VALID_WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 24
CACHE_KEY = hashlib.sha256(b"test-photo-user-a").hexdigest()


async def _register(client: httpx.AsyncClient, email: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Tester"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture(autouse=True)
def _isolated_prediction_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "PREDICTION_STORAGE_DIR", str(tmp_path / "pred"))
    monkeypatch.setattr(settings, "SUPABASE_URL", None)
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", None)


@pytest.mark.asyncio
async def test_prediction_endpoints_require_auth(client: httpx.AsyncClient):
    r1 = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY})
    assert r1.status_code == 401

    r2 = await client.get("/api/v1/prediction/jobs/job_123")
    assert r2.status_code == 401

    r3 = await client.patch("/api/v1/prediction/jobs/job_123", json={"status": "running"})
    assert r3.status_code == 401

    r4 = await client.delete("/api/v1/prediction/jobs/job_123")
    assert r4.status_code == 401

    r5 = await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/7", content=VALID_PNG)
    assert r5.status_code == 401

    r6 = await client.get(f"/api/v1/prediction/images/{CACHE_KEY}/7")
    assert r6.status_code == 401


@pytest.mark.asyncio
async def test_prediction_full_lifecycle_and_user_isolation(client: httpx.AsyncClient):
    user_a = await _register(client, "pred_a@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    client.cookies.clear()

    user_b = await _register(client, "pred_b@example.com")
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}
    client.cookies.clear()

    # 1. Create job as user A
    create_resp = await client.post(
        "/api/v1/prediction/jobs",
        json={"cacheKey": CACHE_KEY, "detectedGender": "female"},
        headers=headers_a,
    )
    assert create_resp.status_code == 201, create_resp.text
    job = create_resp.json()
    job_id = job["jobId"]
    assert job["status"] == "queued"
    assert job["cached"] is False
    assert job["completedMilestones"] == {}

    # 2. User B cannot see, update, or delete User A's job
    assert (await client.get(f"/api/v1/prediction/jobs/{job_id}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(f"/api/v1/prediction/jobs/{job_id}", json={"status": "failed"}, headers=headers_b)
    ).status_code == 404
    assert (await client.delete(f"/api/v1/prediction/jobs/{job_id}", headers=headers_b)).status_code == 404

    # 3. Upload valid milestones (PNG, JPEG, WebP) as User A
    for day, payload in ((7, VALID_PNG), (14, VALID_JPEG), (28, VALID_WEBP)):
        up = await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/{day}", content=payload, headers=headers_a)
        assert up.status_code == 204, up.text

    # 4. Patch job to done
    patch_resp = await client.patch(
        f"/api/v1/prediction/jobs/{job_id}",
        json={
            "status": "done",
            "completedDays": [7, 14, 28],
            "progress": {"current": 3, "total": 3, "percent": 100, "stageMessage": "Done"},
        },
        headers=headers_a,
    )
    assert patch_resp.status_code == 200
    done_job = patch_resp.json()
    assert done_job["status"] == "done"
    assert set(done_job["completedMilestones"].keys()) == {"7", "14", "28"}
    assert done_job["completedMilestones"]["7"] == f"/api/v1/prediction/images/{CACHE_KEY}/7"

    # 5. User A can read images with private headers; User B gets 404
    img_a = await client.get(f"/api/v1/prediction/images/{CACHE_KEY}/7", headers=headers_a)
    assert img_a.status_code == 200
    assert img_a.content == VALID_PNG
    assert img_a.headers["content-type"] == "image/png"
    assert "private" in img_a.headers["cache-control"]
    assert img_a.headers["x-content-type-options"] == "nosniff"

    img_b = await client.get(f"/api/v1/prediction/images/{CACHE_KEY}/7", headers=headers_b)
    assert img_b.status_code == 404

    # 6. Subsequent create for same user + cache_key hits cache immediately
    cached_resp = await client.post(
        "/api/v1/prediction/jobs",
        json={"cacheKey": CACHE_KEY, "detectedGender": "female"},
        headers=headers_a,
    )
    assert cached_resp.status_code == 201
    cached_job = cached_resp.json()
    assert cached_job["cached"] is True
    assert cached_job["status"] == "done"
    assert cached_job["completedDays"] == [7, 14, 28]

    # 7. Delete job wipes images and job row
    del_resp = await client.delete(f"/api/v1/prediction/jobs/{job_id}", headers=headers_a)
    assert del_resp.status_code == 204
    assert (await client.get(f"/api/v1/prediction/jobs/{job_id}", headers=headers_a)).status_code == 404
    assert (await client.get(f"/api/v1/prediction/images/{CACHE_KEY}/7", headers=headers_a)).status_code == 404


@pytest.mark.asyncio
async def test_prediction_image_rejects_spoofed_payloads(client: httpx.AsyncClient):
    user = await _register(client, "pred_mime@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    client.cookies.clear()

    created = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)
    assert created.status_code == 201

    for bad_payload in (b"", b"<svg onload=alert(1)>", b"<html>not an image</html>"):
        resp = await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/7", content=bad_payload, headers=headers)
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_prediction_expired_job_can_still_be_deleted_and_cleans_siblings(client: httpx.AsyncClient):
    user = await _register(client, "pred_expire_del@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    client.cookies.clear()

    r1 = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)
    assert r1.status_code == 201
    job_1 = r1.json()["jobId"]

    for day in (7, 14, 28):
        assert (
            await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/{day}", content=VALID_PNG, headers=headers)
        ).status_code == 204

    assert (
        await client.patch(
            f"/api/v1/prediction/jobs/{job_1}",
            json={"status": "done", "completedDays": [7, 14, 28]},
            headers=headers,
        )
    ).status_code == 200

    # Sibling job referencing the same cache_key
    r2 = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)
    assert r2.status_code == 201
    job_2 = r2.json()["jobId"]

    # Expire both jobs past TTL
    stale = datetime.now(timezone.utc) - timedelta(seconds=settings.PREDICTION_JOB_TTL_SECONDS + 60)
    async with async_session_maker() as db:
        rows = (await db.scalars(select(PredictionJob).where(PredictionJob.job_id.in_([job_1, job_2])))).all()
        for row in rows:
            row.updated_at = stale
        await db.commit()

    # Reading expired job still returns 404, but deleting succeeds and cleans images + sibling rows
    assert (await client.get(f"/api/v1/prediction/jobs/{job_1}", headers=headers)).status_code == 404
    assert (await client.delete(f"/api/v1/prediction/jobs/{job_1}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/v1/prediction/images/{CACHE_KEY}/7", headers=headers)).status_code == 404

    async with async_session_maker() as db:
        remaining = (await db.scalars(select(PredictionJob).where(PredictionJob.cache_key == CACHE_KEY))).all()
        assert remaining == []


@pytest.mark.asyncio
async def test_prediction_upload_requires_active_job_and_enforces_size_limit(client: httpx.AsyncClient):
    user = await _register(client, "pred_upload_guard@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    client.cookies.clear()

    # 1. No job -> rejected
    assert (
        await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/7", content=VALID_PNG, headers=headers)
    ).status_code == 409

    # 2. Active queued job allows bounded upload, rejects >10MB (header + chunked stream)
    job_id = (await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)).json()["jobId"]

    too_big_header = await client.put(
        f"/api/v1/prediction/images/{CACHE_KEY}/7",
        content=VALID_PNG,
        headers={**headers, "Content-Length": str(MAX_IMAGE_BYTES + 1)},
    )
    assert too_big_header.status_code == 413

    async def oversized_stream():
        chunk = b"\x89PNG\r\n\x1a\n" + b"\x00" * (1024 * 1024 - 8)
        yield chunk
        for _ in range(10):
            yield b"\x00" * (1024 * 1024)

    too_big_stream = await client.put(
        f"/api/v1/prediction/images/{CACHE_KEY}/7",
        content=oversized_stream(),
        headers=headers,
    )
    assert too_big_stream.status_code == 413

    # 3. Done job rejects subsequent uploads
    assert (
        await client.patch(f"/api/v1/prediction/jobs/{job_id}", json={"status": "done"}, headers=headers)
    ).status_code == 200
    assert (
        await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/7", content=VALID_PNG, headers=headers)
    ).status_code == 409


@pytest.mark.asyncio
async def test_prediction_patch_validation_and_terminal_state_guards(client: httpx.AsyncClient):
    user = await _register(client, "pred_patch@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    client.cookies.clear()

    job_id = (await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)).json()["jobId"]

    # >3 items rejected by schema
    too_many = await client.patch(
        f"/api/v1/prediction/jobs/{job_id}",
        json={"completedDays": [7, 14, 28, 7]},
        headers=headers,
    )
    assert too_many.status_code == 422

    # Unordered / duplicate completedDays deduplicated and ordered against MILESTONE_DAYS
    deduped = await client.patch(
        f"/api/v1/prediction/jobs/{job_id}",
        json={"status": "done", "completedDays": [28, 7, 28]},
        headers=headers,
    )
    assert deduped.status_code == 200
    assert deduped.json()["completedDays"] == [7, 28]

    # Terminal 'done' state rejects subsequent PATCH transitions with 409
    after_done = await client.patch(
        f"/api/v1/prediction/jobs/{job_id}",
        json={"status": "running"},
        headers=headers,
    )
    assert after_done.status_code == 409

    # Terminal 'failed' state also rejects subsequent PATCH transitions with 409
    other_key = hashlib.sha256(b"other-photo").hexdigest()
    job_2 = (await client.post("/api/v1/prediction/jobs", json={"cacheKey": other_key}, headers=headers)).json()["jobId"]
    assert (
        await client.patch(f"/api/v1/prediction/jobs/{job_2}", json={"status": "failed"}, headers=headers)
    ).status_code == 200
    assert (
        await client.patch(f"/api/v1/prediction/jobs/{job_2}", json={"status": "done"}, headers=headers)
    ).status_code == 409


@pytest.mark.asyncio
async def test_prediction_per_user_rate_limit(client: httpx.AsyncClient):
    user = await _register(client, "pred_limit@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    client.cookies.clear()

    for i in range(settings.PREDICTION_MAX_REQUESTS_PER_USER):
        r = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)
        assert r.status_code == 201, f"request {i + 1} failed: {r.text}"

    blocked = await client.post("/api/v1/prediction/jobs", json={"cacheKey": CACHE_KEY}, headers=headers)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


@pytest.mark.asyncio
async def test_supabase_prediction_storage_adapter():
    stored: dict[str, bytes] = {}
    forced_status: dict[str, int] = {}
    legacy_400_missing = False

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "sb_secret_test"
        assert request.headers["authorization"] == "Bearer sb_secret_test"
        path = request.url.path
        is_info = path.startswith("/storage/v1/object/info/")
        key_path = path.replace("/storage/v1/object/info/", "/storage/v1/object/", 1) if is_info else path
        route_key = "INFO" if is_info else request.method
        if route_key in forced_status:
            return httpx.Response(forced_status[route_key], json={"error": "forced"})
        if request.method == "POST":
            stored[key_path] = request.content
            return httpx.Response(200, json={"Key": key_path})
        if request.method == "GET" and is_info:
            if key_path in stored:
                return httpx.Response(200, json={"name": key_path})
            if legacy_400_missing:
                return httpx.Response(400, json={"statusCode": "404", "error": "not_found", "message": "Object not found"})
            return httpx.Response(404)
        if request.method == "GET":
            if key_path in stored:
                return httpx.Response(200, content=stored[key_path])
            if legacy_400_missing:
                return httpx.Response(400, json={"statusCode": "404", "code": "NoSuchKey"})
            return httpx.Response(404)
        if request.method == "DELETE":
            payload = json.loads(request.content.decode("utf-8"))
            for prefix in payload.get("prefixes", []):
                stored.pop(f"/storage/v1/object/predictions/{prefix}", None)
            return httpx.Response(200, json=[])
        return httpx.Response(405)

    storage = SupabasePredictionStorage(
        supabase_url="https://demo.supabase.co",
        secret_key="sb_secret_test",
        bucket="predictions",
        transport=httpx.MockTransport(handler),
    )

    for day in (7, 14, 28):
        mime = await storage.save_milestone(42, CACHE_KEY, day, VALID_PNG)
        assert mime == "image/png"

    assert await storage.has_all_milestones(42, CACHE_KEY) is True
    read_back = await storage.read_milestone(42, CACHE_KEY, 7)
    assert read_back == (VALID_PNG, "image/png")

    # Overwriting Day 7 PNG with JPEG deletes the old .png sibling without disturbing Day 14/28
    assert await storage.save_milestone(42, CACHE_KEY, 7, VALID_JPEG) == "image/jpeg"
    assert f"/storage/v1/object/predictions/users/42/cache/{CACHE_KEY}/day_7.png" not in stored
    assert await storage.read_milestone(42, CACHE_KEY, 7) == (VALID_JPEG, "image/jpeg")
    assert await storage.has_all_milestones(42, CACHE_KEY) is True

    # Legacy Supabase 400 + statusCode:"404"/NoSuchKey is treated as missing (not 502)
    legacy_400_missing = True
    assert await storage.read_milestone(42, CACHE_KEY, 7) == (VALID_JPEG, "image/jpeg")
    assert await storage.has_milestone(42, CACHE_KEY, 7) is True
    legacy_400_missing = False

    # Oversized object in storage is never returned by read_milestone (streaming bound)
    stored[f"/storage/v1/object/predictions/users/42/cache/{CACHE_KEY}/day_7.png"] = (
        VALID_PNG + b"\x00" * MAX_IMAGE_BYTES
    )
    assert await storage.read_milestone(42, CACHE_KEY, 7) is None
    stored.pop(f"/storage/v1/object/predictions/users/42/cache/{CACHE_KEY}/day_7.png", None)

    # Upstream 400 (non-not_found), 403, and 5xx errors on INFO, GET, and DELETE are raised rather than hidden
    forced_status["INFO"] = 403
    with pytest.raises(httpx.HTTPStatusError):
        await storage.has_milestone(42, CACHE_KEY, 7)
    forced_status["INFO"] = 400
    with pytest.raises(httpx.HTTPStatusError):
        await storage.has_milestone(42, CACHE_KEY, 7)
    forced_status.pop("INFO")

    forced_status["GET"] = 500
    with pytest.raises(httpx.HTTPStatusError):
        await storage.read_milestone(42, CACHE_KEY, 7)
    forced_status.pop("GET")

    forced_status["DELETE"] = 500
    with pytest.raises(httpx.HTTPStatusError):
        await storage.delete_milestones(42, CACHE_KEY)
    forced_status.pop("DELETE")

    await storage.delete_milestones(42, CACHE_KEY)
    assert await storage.has_all_milestones(42, CACHE_KEY) is False
