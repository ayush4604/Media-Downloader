from __future__ import annotations

import asyncio
import importlib.util
import mimetypes
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import settings
from app.providers.base import BaseProvider, ProviderFormat, ProviderResult, ProviderUnavailableError, UnsupportedMediaError

SUPPORTED_HOST_HINTS = (
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "facebook.com",
    "fb.watch",
    "tiktok.com",
    "twitter.com",
    "x.com",
    "soundcloud.com",
)

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}


def _unwrap_playlist(info: dict) -> dict:
    if info.get("_type") != "playlist":
        return info

    entries = [entry for entry in info.get("entries", []) if entry]
    if entries:
        return entries[0]
    return info


def _infer_media_type(formats: list[ProviderFormat], info: dict) -> str:
    ext = str(info.get("ext") or "").lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if any(item.has_video for item in formats):
        return "video"
    if any(item.has_audio for item in formats):
        return "audio"
    return "file"


def _is_storyboard_or_preview_format(entry: dict, download_url: str, format_code: str) -> bool:
    format_note = str(entry.get("format_note") or "").lower()
    format_name = str(entry.get("format") or "").lower()
    protocol = str(entry.get("protocol") or "").lower()
    ext = str(entry.get("ext") or "").lower()
    acodec = str(entry.get("acodec") or "none").lower()
    vcodec = str(entry.get("vcodec") or "none").lower()
    lower_url = download_url.lower()
    lower_code = format_code.lower()

    if "storyboard" in format_note or "storyboard" in format_name:
        return True
    if lower_code.startswith("sb"):
        return True
    if "i.ytimg.com/sb/" in lower_url:
        return True
    if protocol in {"mhtml", "images"}:
        return True
    if acodec == "none" and vcodec == "none":
        return True
    if ext in {"mhtml", "jpg", "jpeg", "png", "webp"} and acodec == "none" and vcodec == "none":
        return True
    return False


class YtDlpProvider(BaseProvider):
    name = "yt-dlp"

    def can_handle(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return any(fragment in host for fragment in SUPPORTED_HOST_HINTS)

    async def analyze(self, url: str) -> ProviderResult:
        if importlib.util.find_spec("yt_dlp") is None:
            raise ProviderUnavailableError("yt-dlp is not installed yet. Run `pip install -r requirements.txt` first.")

        import yt_dlp

        options = {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "no_warnings": True,
            "extract_flat": False,
            "socket_timeout": settings.request_timeout_seconds,
        }
        cookies_path = settings.ytdlp_cookies_path
        if cookies_path:
            cookie_file = Path(cookies_path)
            if cookie_file.exists() and cookie_file.is_file():
                options["cookiefile"] = str(cookie_file)

        def extract_info() -> dict:
            with yt_dlp.YoutubeDL(options) as downloader:
                return downloader.extract_info(url, download=False)

        try:
            raw_info = await asyncio.to_thread(extract_info)
        except Exception as exc:
            message = str(exc)
            if "Sign in to confirm you’re not a bot" in message or "Sign in to confirm you're not a bot" in message:
                raise UnsupportedMediaError(
                    "YouTube blocked this cloud request. Set YTDLP_COOKIES_PATH to a valid cookies.txt file in deployment and retry."
                ) from exc
            raise UnsupportedMediaError(f"Unable to extract media from this link: {exc}") from exc

        info = _unwrap_playlist(raw_info)
        collected_formats: list[ProviderFormat] = []
        seen: set[tuple[str, str]] = set()

        for entry in info.get("formats", []):
            download_url = entry.get("url")
            format_code = str(entry.get("format_id") or entry.get("format") or "")
            if not download_url or not format_code:
                continue
            if _is_storyboard_or_preview_format(entry, str(download_url), format_code):
                continue

            dedupe_key = (format_code, download_url)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            ext = str(entry.get("ext") or "bin")
            width = entry.get("width")
            height = entry.get("height")
            resolution = f"{width}x{height}" if width and height else entry.get("resolution")
            quality = entry.get("format_note") or entry.get("quality_label") or entry.get("format")
            acodec = str(entry.get("acodec") or "none")
            vcodec = str(entry.get("vcodec") or "none")
            has_audio = acodec != "none"
            has_video = vcodec != "none"
            mime_type = entry.get("mime_type") or mimetypes.guess_type(f"file.{ext}")[0]

            label_bits = [part for part in (quality, resolution, ext.upper()) if part]
            label = " | ".join(label_bits) or f"Format {format_code}"

            collected_formats.append(
                ProviderFormat(
                    format_code=format_code,
                    label=label,
                    extension=ext,
                    quality=quality,
                    resolution=resolution,
                    filesize_bytes=entry.get("filesize") or entry.get("filesize_approx"),
                    mime_type=mime_type,
                    has_audio=has_audio,
                    has_video=has_video,
                    is_original=False,
                    download_url=download_url,
                    extra_data={
                        "protocol": entry.get("protocol"),
                        "format": entry.get("format"),
                    },
                )
            )

        if not collected_formats and info.get("url"):
            ext = str(info.get("ext") or "bin")
            collected_formats.append(
                ProviderFormat(
                    format_code="original",
                    label="Best available",
                    extension=ext,
                    quality="Best available",
                    resolution=None,
                    filesize_bytes=info.get("filesize"),
                    mime_type=mimetypes.guess_type(f"file.{ext}")[0],
                    has_audio=True,
                    has_video=ext not in {"mp3", "m4a", "wav", "aac", "ogg", "flac"},
                    is_original=True,
                    download_url=info.get("url"),
                )
            )

        if not collected_formats:
            raise UnsupportedMediaError("No downloadable formats were found for this link.")

        collected_formats[0].is_original = True

        return ProviderResult(
            source_name=str(info.get("extractor_key") or "yt-dlp"),
            media_type=_infer_media_type(collected_formats, info),
            title=str(info.get("title") or "Untitled media"),
            thumbnail_url=info.get("thumbnail"),
            duration_seconds=info.get("duration"),
            extractor_name="yt-dlp",
            formats=collected_formats,
        )

