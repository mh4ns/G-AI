"""Private biometric photo storage for Progress Photos (UC-4.2, ADR-0004).

Reuses the image magic-byte validation and 10MB cap from prediction_storage.
Uses Supabase Private Storage (`progress-photos` bucket) when configured, with
a local private directory fallback for local dev and SQLite tests.
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from pathlib import Path
from typing import Optional, Tuple

import httpx

from app.core.config import BACKEND_DIR, settings
from app.services.prediction_storage import (
    InvalidImageError,
    MAX_IMAGE_BYTES,
    MIME_TO_EXT,
    detect_image_mime,
    validate_image_payload,
)

_SAFE_OBJECT_PATH_RE = re.compile(r"^users/(\d+)/photos/[a-f0-9]{32}\.(png|webp|jpg)$")


def build_photo_object_path(user_id: int, mime: str) -> str:
    ext = MIME_TO_EXT.get(mime)
    if not ext:
        raise InvalidImageError("Unsupported image format.")
    return f"users/{user_id}/photos/{uuid.uuid4().hex}.{ext}"


def _assert_owned_path(user_id: int, storage_path: str) -> None:
    match = _SAFE_OBJECT_PATH_RE.match(storage_path)
    if not match or int(match.group(1)) != user_id:
        raise ValueError("Invalid or unauthorized progress photo storage path.")


class LocalProgressPhotoStorage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.bucket = settings.PROGRESS_PHOTO_STORAGE_BUCKET

    def _file_path(self, user_id: int, storage_path: str) -> Path:
        _assert_owned_path(user_id, storage_path)
        return self.root / storage_path

    async def save_photo(self, user_id: int, data: bytes) -> Tuple[str, str]:
        mime = validate_image_payload(data)
        storage_path = build_photo_object_path(user_id, mime)

        def _write() -> None:
            target = self._file_path(user_id, storage_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass

        await asyncio.to_thread(_write)
        return storage_path, mime

    async def read_photo(self, user_id: int, storage_path: str) -> Optional[Tuple[bytes, str]]:
        try:
            target = self._file_path(user_id, storage_path)
        except ValueError:
            return None

        def _read() -> Optional[Tuple[bytes, str]]:
            if not target.is_file():
                return None
            data = target.read_bytes()
            if len(data) > MAX_IMAGE_BYTES:
                return None
            mime = detect_image_mime(data)
            return (data, mime) if mime else None

        return await asyncio.to_thread(_read)

    async def delete_photo(self, user_id: int, storage_path: str) -> None:
        try:
            target = self._file_path(user_id, storage_path)
        except ValueError:
            return
        await asyncio.to_thread(lambda: target.unlink(missing_ok=True))


class SupabaseProgressPhotoStorage:
    """Supabase Private Storage REST client for progress-photos (server-side secret key only)."""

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

    @staticmethod
    def _is_not_found(resp: httpx.Response) -> bool:
        if resp.status_code == 404:
            return True
        if resp.status_code == 400:
            try:
                body = resp.json()
            except ValueError:
                body = {}
            status_code = str(body.get("statusCode", ""))
            error_code = str(body.get("error", "")).lower()
            message = str(body.get("message", "")).lower()
            if status_code == "404" or "not_found" in error_code or "nosuchkey" in error_code or "not found" in message:
                return True
        return False

    async def save_photo(self, user_id: int, data: bytes) -> Tuple[str, str]:
        mime = validate_image_payload(data)
        storage_path = build_photo_object_path(user_id, mime)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{storage_path}"
        headers = {**self.headers, "Content-Type": mime, "x-upsert": "false"}
        async with self._client() as client:
            resp = await client.post(url, content=data, headers=headers)
            resp.raise_for_status()
        return storage_path, mime

    async def read_photo(self, user_id: int, storage_path: str) -> Optional[Tuple[bytes, str]]:
        try:
            _assert_owned_path(user_id, storage_path)
        except ValueError:
            return None
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{storage_path}"
        async with self._client() as client:
            async with client.stream("GET", url, headers=self.headers) as resp:
                if resp.status_code == 404:
                    return None
                if resp.status_code == 400:
                    await resp.aread()
                    if self._is_not_found(resp):
                        return None
                    resp.raise_for_status()
                resp.raise_for_status()
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_IMAGE_BYTES:
                        return None
                data = bytes(buf)
                mime = detect_image_mime(data)
                return (data, mime) if mime else None

    async def delete_photo(self, user_id: int, storage_path: str) -> None:
        try:
            _assert_owned_path(user_id, storage_path)
        except ValueError:
            return
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        async with self._client() as client:
            resp = await client.request(
                "DELETE",
                url,
                headers={**self.headers, "Content-Type": "application/json"},
                json={"prefixes": [storage_path]},
            )
            if not self._is_not_found(resp):
                resp.raise_for_status()


def get_progress_photo_storage():
    if settings.SUPABASE_URL and settings.SUPABASE_SECRET_KEY:
        return SupabaseProgressPhotoStorage(
            supabase_url=settings.SUPABASE_URL,
            secret_key=settings.SUPABASE_SECRET_KEY,
            bucket=settings.PROGRESS_PHOTO_STORAGE_BUCKET,
        )
    root = (
        Path(settings.PROGRESS_PHOTO_STORAGE_DIR)
        if settings.PROGRESS_PHOTO_STORAGE_DIR
        else BACKEND_DIR / ".data" / "progress-photos"
    )
    return LocalProgressPhotoStorage(root)
