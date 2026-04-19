from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class AnalyzeRequest(BaseModel):
    url: HttpUrl


class MediaFormatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    format_code: str
    label: str
    extension: str
    quality: str | None = None
    resolution: str | None = None
    filesize_bytes: int | None = None
    mime_type: str | None = None
    has_audio: bool
    has_video: bool
    is_original: bool


class MediaJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_url: str
    source_name: str
    media_type: str
    title: str
    thumbnail_url: str | None = None
    duration_seconds: int | None = None
    status: str
    error_message: str | None = None
    created_at: datetime
    formats: list[MediaFormatResponse] = Field(default_factory=list)


class DownloadSelection(BaseModel):
    format_id: str
