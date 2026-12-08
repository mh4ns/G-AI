"""Tests for durable Digital Twin prediction jobs, throttling, and private storage."""

import hashlib
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.services.prediction_storage import SupabasePredictionStorage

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

    for bad_payload in (b"", b"<svg onload=alert(1)>", b"<html>not an image</html>"):
        resp = await client.put(f"/api/v1/prediction/images/{CACHE_KEY}/7", content=bad_payload, headers=headers)
        assert resp.status_code == 400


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

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "sb_secret_test"
        assert request.headers["authorization"] == "Bearer sb_secret_test"
        path = request.url.path
        if request.method == "POST":
            stored[path] = request.content
            return httpx.Response(200, json={"Key": path})
        if request.method == "HEAD":
            return httpx.Response(200 if path in stored else 404)
        if request.method == "GET":
            if path in stored:
                return httpx.Response(200, content=stored[path])
            return httpx.Response(404)
        if request.method == "DELETE":
            stored.clear()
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

    await storage.delete_milestones(42, CACHE_KEY)
    assert await storage.has_all_milestones(42, CACHE_KEY) is False
