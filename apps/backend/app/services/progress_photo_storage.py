"""Private biometric photo storage for Progress Photos (UC-4.2, ADR-0004).

Reuses magic-byte validation and 10MB cap from prediction_storage, canonical
object paths from body_metrics, and strips EXIF/GPS/text metadata server-side
before persisting.
"""

from __future__ import annotations

import asyncio
import os
import re
import struct
import uuid
from pathlib import Path
from typing import Optional, Tuple

import httpx

from app.core.config import BACKEND_DIR, settings
from app.services.body_metrics import build_progress_photo_path
from app.services.prediction_storage import (
    InvalidImageError,
    MAX_IMAGE_BYTES,
    MIME_TO_EXT,
    detect_image_mime,
    validate_image_payload,
)

_SAFE_OBJECT_PATH_RE = re.compile(r"^users/(\d+)/[A-Za-z0-9_-]{1,128}\.(png|webp|jpg|jpeg)$")
_PNG_METADATA_CHUNKS = frozenset({b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"})
_WEBP_METADATA_CHUNKS = frozenset({b"EXIF", b"XMP "})


def _strip_jpeg_metadata(data: bytes) -> bytes:
    """Removes EXIF/XMP/IPTC/comment segments (APP1..APP13, COM) from JPEG."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return data
    out = bytearray(b"\xff\xd8")
    i = 2
    n = len(data)
    while i < n:
        if data[i] != 0xFF:
            out.extend(data[i:])
            break
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        # Standalone markers (SOI/EOI/RST0..7/TEM) or Start of Scan (entropy data follows)
        if marker == 0xD9:  # EOI
            out.extend(b"\xff\xd9")
            break
        if marker == 0xDA:  # SOS -> copy rest of stream verbatim
            out.extend(bytes((0xFF, marker)))
            out.extend(data[i:])
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            out.extend(bytes((0xFF, marker)))
            continue
        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            out.extend(bytes((0xFF, marker)))
            out.extend(data[i:])
            break
        # Drop APP1..APP13 (0xE1..0xED: EXIF, XMP, ICC/IPTC) and COM (0xFE)
        if not (0xE1 <= marker <= 0xED or marker == 0xFE):
            out.extend(bytes((0xFF, marker)))
            out.extend(data[i : i + seg_len])
        i += seg_len
    return bytes(out)


def _strip_png_metadata(data: bytes) -> bytes:
    """Removes ancillary metadata chunks (eXIf, tEXt, zTXt, iTXt, tIME) from PNG."""
    sig = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(sig):
        return data
    out = bytearray(sig)
    i = 8
    n = len(data)
    while i + 12 <= n:
        length = struct.unpack(">I", data[i : i + 4])[0]
        chunk_type = data[i + 4 : i + 8]
        total = 12 + length
        if i + total > n:
            out.extend(data[i:])
            break
        if chunk_type not in _PNG_METADATA_CHUNKS:
            out.extend(data[i : i + total])
        i += total
    return bytes(out)


def _strip_webp_metadata(data: bytes) -> bytes:
    """Removes EXIF and XMP RIFF chunks from WebP and updates container size."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return data
    body = bytearray(b"WEBP")
    i = 12
    n = len(data)
    while i + 8 <= n:
        fourcc = data[i : i + 4]
        chunk_size = struct.unpack("<I", data[i + 4 : i + 8])[0]
        padded = chunk_size + (chunk_size % 2)
        if i + 8 + padded > n:
            body.extend(data[i:])
            break
        if fourcc not in _WEBP_METADATA_CHUNKS:
            chunk = bytearray(data[i : i + 8 + padded])
            if fourcc == b"VP8X" and len(chunk) >= 12:
                # Clear EXIF (bit 3) and XMP (bit 2) flags in VP8X header byte
                chunk[8] &= ~(0x08 | 0x04)
            body.extend(chunk)
        i += 8 + padded
    return b"RIFF" + struct.pack("<I", len(body)) + bytes(body)


def strip_image_metadata(data: bytes, mime: str) -> bytes:
    if mime == "image/jpeg":
        return _strip_jpeg_metadata(data)
    if mime == "image/png":
        return _strip_png_metadata(data)
    if mime == "image/webp":
        return _strip_webp_metadata(data)
    return data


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

    async def save_photo(self, user_id: int, data: bytes) -> Tuple[str, str, bytes]:
        mime = validate_image_payload(data)
        sanitized = strip_image_metadata(data, mime)
        storage_path = build_progress_photo_path(user_id, uuid.uuid4().hex, MIME_TO_EXT[mime])

        def _write() -> None:
            target = self._file_path(user_id, storage_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(sanitized)
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass

        await asyncio.to_thread(_write)
        return storage_path, mime, sanitized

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

    async def save_photo(self, user_id: int, data: bytes) -> Tuple[str, str, bytes]:
        mime = validate_image_payload(data)
        sanitized = strip_image_metadata(data, mime)
        storage_path = build_progress_photo_path(user_id, uuid.uuid4().hex, MIME_TO_EXT[mime])
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{storage_path}"
        headers = {**self.headers, "Content-Type": mime, "x-upsert": "false"}
        async with self._client() as client:
            resp = await client.post(url, content=sanitized, headers=headers)
            resp.raise_for_status()
        return storage_path, mime, sanitized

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
                raw_cl = resp.headers.get("content-length")
                if raw_cl and raw_cl.isdigit() and int(raw_cl) > MAX_IMAGE_BYTES:
                    return None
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
