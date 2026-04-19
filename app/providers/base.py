from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class ProviderUnavailableError(RuntimeError):
    """Raised when a provider cannot run because a dependency is missing."""


class UnsupportedMediaError(RuntimeError):
    """Raised when a provider cannot extract media from a link."""


@dataclass(slots=True)
class ProviderFormat:
    format_code: str
    label: str
    extension: str
    quality: str | None = None
    resolution: str | None = None
    filesize_bytes: int | None = None
    mime_type: str | None = None
    has_audio: bool = False
    has_video: bool = False
    is_original: bool = False
    download_url: str | None = None
    extra_data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ProviderResult:
    source_name: str
    media_type: str
    title: str
    thumbnail_url: str | None
    duration_seconds: int | None
    extractor_name: str
    formats: list[ProviderFormat]


class BaseProvider(ABC):
    name = "base"

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True when the provider can likely analyze the URL."""

    @abstractmethod
    async def analyze(self, url: str) -> ProviderResult:
        """Extract metadata and download formats from the URL."""
