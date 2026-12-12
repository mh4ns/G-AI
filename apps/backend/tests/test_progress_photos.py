import pytest

from app.core.config import settings
from app.services.prediction_storage import MAX_IMAGE_BYTES

# Minimal valid 1x1 PNG
VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def _register(client, email: str):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Photo Tester"},
    )
    assert res.status_code == 201


@pytest.mark.asyncio
async def test_progress_photos_crud_and_cross_user_isolation(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROGRESS_PHOTO_STORAGE_DIR", str(tmp_path / "photos"))
    monkeypatch.setattr(settings, "SUPABASE_URL", None)
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", None)

    # Unauthenticated -> 401
    assert (await client.get("/api/v1/body/progress-photos")).status_code == 401

    await _register(client, "photo-u1@example.com")

    # Upload front & side photos
    up1 = await client.post(
        "/api/v1/body/progress-photos",
        data={"angle": "front", "local_date": "2026-12-01"},
        files={"file": ("front.png", VALID_PNG, "image/png")},
    )
    assert up1.status_code == 201
    p1 = up1.json()
    assert p1["angle"] == "front"
    assert p1["mime_type"] == "image/png"
    assert p1["image_url"] == f"/api/v1/body/progress-photos/{p1['id']}/image"

    up2 = await client.post(
        "/api/v1/body/progress-photos",
        data={"angle": "side"},
        files={"file": ("side.png", VALID_PNG, "image/png")},
    )
    assert up2.status_code == 201

    # Invalid magic bytes -> 400
    bad = await client.post(
        "/api/v1/body/progress-photos",
        data={"angle": "back"},
        files={"file": ("evil.png", b"not-a-real-image", "image/png")},
    )
    assert bad.status_code == 400

    # Oversized upload -> 413
    oversized = await client.post(
        "/api/v1/body/progress-photos",
        data={"angle": "back"},
        files={"file": ("huge.png", VALID_PNG + b"0" * MAX_IMAGE_BYTES, "image/png")},
    )
    assert oversized.status_code == 413

    # Filter by angle
    front_only = await client.get("/api/v1/body/progress-photos?angle=front")
    assert front_only.status_code == 200
    assert len(front_only.json()) == 1

    # Stream own image bytes
    img = await client.get(p1["image_url"])
    assert img.status_code == 200
    assert img.content == VALID_PNG
    assert img.headers["cache-control"] == "private, no-store"
    assert img.headers["x-content-type-options"] == "nosniff"

    # Cross-user isolation: user 2 gets 404 on image and delete, and empty list
    await client.post("/api/v1/auth/logout")
    await _register(client, "photo-u2@example.com")
    assert (await client.get("/api/v1/body/progress-photos")).json() == []
    assert (await client.get(p1["image_url"])).status_code == 404
    assert (await client.delete(f"/api/v1/body/progress-photos/{p1['id']}")).status_code == 404

    # User 1 deletes own photo
    await client.post("/api/v1/auth/logout")
    await client.post(
        "/api/v1/auth/login",
        json={"email": "photo-u1@example.com", "password": "Password123!"},
    )
    assert (await client.delete(f"/api/v1/body/progress-photos/{p1['id']}")).status_code == 204
    assert (await client.get(p1["image_url"])).status_code == 404


def test_strip_jpeg_exif_metadata():
    from app.services.progress_photo_storage import strip_image_metadata

    # Minimal JPEG: SOI + APP1 (fake GPS EXIF) + SOS + EOI
    exif_payload = b"Exif\x00\x00GPS_LAT_10_762622"
    app1 = b"\xff\xe1" + (len(exif_payload) + 2).to_bytes(2, "big") + exif_payload
    jpeg = b"\xff\xd8" + app1 + b"\xff\xda\x00\x02\x00\xff\xd9"
    cleaned = strip_image_metadata(jpeg, "image/jpeg")
    assert b"GPS_LAT" not in cleaned
    assert cleaned.startswith(b"\xff\xd8")
    assert cleaned.endswith(b"\xff\xd9")
