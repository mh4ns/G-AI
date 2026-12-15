"""Private biometric image storage for Digital Twin predictions (ADR-0002, ADR-0004).

Uses Supabase Private Storage (`predictions` bucket, server-side secret key) when
`SUPABASE_URL` and `SUPABASE_SECRET_KEY` are configured; falls back to a local
private directory (`PREDICTION_STORAGE_DIR` or `apps/backend/.data/predictions`)
for local development and SQLite tests.
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Optional, Tuple

import httpx

from app.core.config import BACKEND_DIR, settings

MILESTONE_DAYS: tuple[int, ...] = (7, 14, 28)
CACHE_KEY_RE = re.compile(r"^[a-f0-9]{64}$")
MAX_IMAGE_BYTES = 10 * 1024 * 1024

EXT_TO_MIME: tuple[tuple[str, str], ...] = (
    ("png", "image/png"),
    ("webp", "image/webp"),
    ("jpg", "image/jpeg"),
)
MIME_TO_EXT: dict[str, str] = {
    "image/png": "png",
    "image/webp": "webp",
    "image/jpeg": "jpg",
}


class InvalidImageError(ValueError):
    """Raised when an uploaded image fails magic-byte or size validation."""


def is_valid_cache_key(cache_key: str) -> bool:
    return bool(CACHE_KEY_RE.match(cache_key))


def is_milestone_day(day: int) -> bool:
    return day in MILESTONE_DAYS


def detect_image_mime(data: bytes) -> Optional[str]:
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image_payload(data: bytes) -> str:
    if not data:
        raise InvalidImageError("Empty image payload.")
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError("Image payload exceeds 10MB limit.")
    mime = detect_image_mime(data)
    if not mime:
        raise InvalidImageError("Unsupported or invalid image format (only PNG, JPEG, WebP allowed).")
    return mime


def _object_path(user_id: int, cache_key: str, day: int, ext: str) -> str:
    if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
        raise ValueError("Invalid cache key or milestone day")
    return f"users/{user_id}/cache/{cache_key}/day_{day}.{ext}"


class LocalPredictionStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _file_path(self, user_id: int, cache_key: str, day: int, ext: str) -> Path:
        return self.root / _object_path(user_id, cache_key, day, ext)

    async def save_milestone(self, user_id: int, cache_key: str, day: int, data: bytes) -> str:
        mime = validate_image_payload(data)
        target_ext = MIME_TO_EXT[mime]

        def _write() -> None:
            target = self._file_path(user_id, cache_key, day, target_ext)
            target.parent.mkdir(parents=True, exist_ok=True)
            for ext, _ in EXT_TO_MIME:
                if ext != target_ext:
                    sibling = self._file_path(user_id, cache_key, day, ext)
                    sibling.unlink(missing_ok=True)
            target.write_bytes(data)
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass

        await asyncio.to_thread(_write)
        return mime

    async def has_milestone(self, user_id: int, cache_key: str, day: int) -> bool:
        if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
            return False

        def _exists() -> bool:
            return any(self._file_path(user_id, cache_key, day, ext).is_file() for ext, _ in EXT_TO_MIME)

        return await asyncio.to_thread(_exists)

    async def has_all_milestones(self, user_id: int, cache_key: str) -> bool:
        checks = await asyncio.gather(*(self.has_milestone(user_id, cache_key, d) for d in MILESTONE_DAYS))
        return all(checks)

    async def read_milestone(self, user_id: int, cache_key: str, day: int) -> Optional[Tuple[bytes, str]]:
        if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
            return None

        def _read() -> Optional[Tuple[bytes, str]]:
            for ext, _ in EXT_TO_MIME:
                path = self._file_path(user_id, cache_key, day, ext)
                if not path.is_file():
                    continue
                data = path.read_bytes()
                if len(data) > MAX_IMAGE_BYTES:
                    continue
                mime = detect_image_mime(data)
                if mime:
                    return data, mime
            return None

        return await asyncio.to_thread(_read)

    async def delete_milestones(self, user_id: int, cache_key: str) -> None:
        if not is_valid_cache_key(cache_key):
            return

        def _delete() -> None:
            for day in MILESTONE_DAYS:
                for ext, _ in EXT_TO_MIME:
                    self._file_path(user_id, cache_key, day, ext).unlink(missing_ok=True)

        await asyncio.to_thread(_delete)


class SupabasePredictionStorage:
    """Supabase Private Storage REST client (server-side secret key only)."""

    def __init__(
        self,
        supabase_url: str,
        secret_key: str,
        bucket: str,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.bucket = bucket
        self.headers = {
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
        }
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=30.0, transport=self._transport)

    def _object_url(self, object_path: str) -> str:
        return f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}"

    def _info_url(self, object_path: str) -> str:
        return f"{self.base_url}/storage/v1/object/info/{self.bucket}/{object_path}"

    @staticmethod
    def _is_not_found(resp: httpx.Response) -> bool:
        if resp.status_code == 404:
            return True
        if resp.status_code != 400:
            return False
        try:
            payload = resp.json()
        except ValueError:
            return False
        if not isinstance(payload, dict):
            return False
        return (
            str(payload.get("statusCode", "")) == "404"
            or payload.get("code") == "NoSuchKey"
            or payload.get("error") == "not_found"
        )

    async def save_milestone(self, user_id: int, cache_key: str, day: int, data: bytes) -> str:
        mime = validate_image_payload(data)
        target_ext = MIME_TO_EXT[mime]
        object_path = _object_path(user_id, cache_key, day, target_ext)
        sibling_prefixes = [
            _object_path(user_id, cache_key, day, ext)
            for ext, _ in EXT_TO_MIME
            if ext != target_ext
        ]
        async with self._client() as client:
            resp = await client.post(
                self._object_url(object_path),
                headers={**self.headers, "Content-Type": mime, "x-upsert": "true"},
                content=data,
            )
            resp.raise_for_status()
            if sibling_prefixes:
                del_resp = await client.request(
                    "DELETE",
                    f"{self.base_url}/storage/v1/object/{self.bucket}",
                    headers={**self.headers, "Content-Type": "application/json"},
                    json={"prefixes": sibling_prefixes},
                )
                del_resp.raise_for_status()
        return mime

    async def has_milestone(self, user_id: int, cache_key: str, day: int) -> bool:
        if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
            return False
        async with self._client() as client:
            for ext, _ in EXT_TO_MIME:
                resp = await client.get(
                    self._info_url(_object_path(user_id, cache_key, day, ext)),
                    headers=self.headers,
                )
                if resp.status_code == 200:
                    return True
                if self._is_not_found(resp):
                    continue
                resp.raise_for_status()
        return False

    async def has_all_milestones(self, user_id: int, cache_key: str) -> bool:
        checks = await asyncio.gather(*(self.has_milestone(user_id, cache_key, d) for d in MILESTONE_DAYS))
        return all(checks)

    async def read_milestone(self, user_id: int, cache_key: str, day: int) -> Optional[Tuple[bytes, str]]:
        if not is_valid_cache_key(cache_key) or not is_milestone_day(day):
            return None
        async with self._client() as client:
            for ext, _ in EXT_TO_MIME:
                async with client.stream(
                    "GET",
                    self._object_url(_object_path(user_id, cache_key, day, ext)),
                    headers=self.headers,
                ) as resp:
                    if resp.status_code == 404:
                        continue
                    if resp.status_code == 400:
                        await resp.aread()
                        if self._is_not_found(resp):
                            continue
                    resp.raise_for_status()
                    content_length = resp.headers.get("content-length")
                    if content_length is not None:
                        try:
                            if int(content_length) > MAX_IMAGE_BYTES:
                                return None
                        except ValueError:
                            pass
                    buf = bytearray()
                    oversized = False
                    async for chunk in resp.aiter_bytes():
                        buf.extend(chunk)
                        if len(buf) > MAX_IMAGE_BYTES:
                            oversized = True
                            break
                    if oversized:
                        return None
                    data = bytes(buf)
                    mime = detect_image_mime(data)
                    if mime:
                        return data, mime
        return None

    async def delete_milestones(self, user_id: int, cache_key: str) -> None:
        if not is_valid_cache_key(cache_key):
            return
        prefixes = [
            _object_path(user_id, cache_key, day, ext)
            for day in MILESTONE_DAYS
            for ext, _ in EXT_TO_MIME
        ]
        async with self._client() as client:
            resp = await client.request(
                "DELETE",
                f"{self.base_url}/storage/v1/object/{self.bucket}",
                headers={**self.headers, "Content-Type": "application/json"},
                json={"prefixes": prefixes},
            )
            resp.raise_for_status()


def get_prediction_storage() -> LocalPredictionStorage | SupabasePredictionStorage:
    if settings.SUPABASE_URL and settings.SUPABASE_SECRET_KEY:
        return SupabasePredictionStorage(
            supabase_url=settings.SUPABASE_URL,
            secret_key=settings.SUPABASE_SECRET_KEY,
            bucket=settings.PREDICTION_STORAGE_BUCKET,
        )
    root = (
        Path(settings.PREDICTION_STORAGE_DIR)
        if settings.PREDICTION_STORAGE_DIR
        else BACKEND_DIR / ".data" / "predictions"
    )
    return LocalPredictionStorage(root)
