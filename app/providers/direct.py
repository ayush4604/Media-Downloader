from __future__ import annotations

import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

from app.core.config import settings
from app.providers.base import BaseProvider, ProviderFormat, ProviderResult, UnsupportedMediaError

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v", ".mkv", ".avi"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".ogg", ".m4a", ".flac"}
KNOWN_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS


def detect_media_type(suffix: str) -> str:
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    if suffix in AUDIO_EXTENSIONS:
        return "audio"
    return "file"


class DirectUrlProvider(BaseProvider):
    name = "direct"

    def can_handle(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False

        suffix = Path(unquote(parsed.path)).suffix.lower()
        return suffix in KNOWN_EXTENSIONS

    async def analyze(self, url: str) -> ProviderResult:
        parsed = urlparse(url)
        filename = Path(unquote(parsed.path)).name or "download"
        suffix = Path(filename).suffix.lower()

        if suffix not in KNOWN_EXTENSIONS:
            raise UnsupportedMediaError("Direct-link extraction only works when the file extension is visible.")

        media_type = detect_media_type(suffix)
        mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        filesize = None
        resolved_url = url

        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=settings.request_timeout_seconds,
            ) as client:
                response = await client.head(url)
                response.raise_for_status()
                resolved_url = str(response.url)
                content_length = response.headers.get("content-length")
                if content_length and content_length.isdigit():
                    filesize = int(content_length)
                content_type = response.headers.get("content-type")
                if content_type:
                    mime_type = content_type.split(";", maxsplit=1)[0].strip()
        except Exception:
            pass

        label_map = {
            "video": "Original video",
            "audio": "Original audio",
            "image": "Original image",
            "file": "Original file",
        }

        return ProviderResult(
            source_name="Direct Link",
            media_type=media_type,
            title=filename,
            thumbnail_url=resolved_url if media_type == "image" else None,
            duration_seconds=None,
            extractor_name="direct",
            formats=[
                ProviderFormat(
                    format_code="original",
                    label=label_map[media_type],
                    extension=suffix.removeprefix(".") or "bin",
                    quality="Original",
                    resolution=None,
                    filesize_bytes=filesize,
                    mime_type=mime_type,
                    has_audio=media_type in {"audio", "video"},
                    has_video=media_type == "video",
                    is_original=True,
                    download_url=resolved_url,
                )
            ],
        )
