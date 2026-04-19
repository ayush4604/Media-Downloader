from __future__ import annotations

import re
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.database import get_db
from app.providers.base import UnsupportedMediaError
from app.schemas.media import AnalyzeRequest, MediaJobResponse
from app.services.media_service import media_service

router = APIRouter(prefix="/api/v1/media", tags=["media"])

TURBO_DIRECT_THRESHOLD_BYTES = 25 * 1024 * 1024


def _sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:120] or "download"


def _ascii_filename(value: str) -> str:
    cleaned = _sanitize_filename(value)
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "download"


def _build_filename(title: str | None, extension: str | None) -> str:
    base = _ascii_filename(title or "download")
    ext = (extension or "").strip().lower().lstrip(".")
    ext = re.sub(r"[^a-z0-9]", "", ext)
    if ext:
        return f"{base}.{ext}"
    return base


def _prefer_direct_in_auto(target: dict[str, str | int | bool | None]) -> bool:
    if bool(target.get("has_video")):
        return True

    filesize = target.get("filesize_bytes")
    if isinstance(filesize, int) and filesize >= TURBO_DIRECT_THRESHOLD_BYTES:
        return True

    return False


async def _close_stream(response: httpx.Response, client: httpx.AsyncClient) -> None:
    await response.aclose()
    await client.aclose()


def _proxy_request_headers(request: Request) -> dict[str, str]:
    headers: dict[str, str] = {}
    range_header = request.headers.get("range")
    if range_header:
        headers["Range"] = range_header

    # Forwarding user agent and language often improves CDN path compatibility.
    user_agent = request.headers.get("user-agent")
    if user_agent:
        headers["User-Agent"] = user_agent

    accept_language = request.headers.get("accept-language")
    if accept_language:
        headers["Accept-Language"] = accept_language

    return headers


@router.post("/analyze", response_model=MediaJobResponse)
async def analyze_media(payload: AnalyzeRequest, db: Session = Depends(get_db)) -> MediaJobResponse:
    try:
        return await media_service.analyze(db, str(payload.url))
    except UnsupportedMediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to analyze the provided link right now.",
        ) from exc


@router.get("/jobs", response_model=list[MediaJobResponse])
def recent_jobs(
    limit: int = Query(default=6, ge=1, le=24),
    db: Session = Depends(get_db),
) -> list[MediaJobResponse]:
    return media_service.list_recent_jobs(db, limit=limit)


@router.get("/jobs/{job_id}", response_model=MediaJobResponse)
def get_job(job_id: str, db: Session = Depends(get_db)) -> MediaJobResponse:
    try:
        return media_service.get_job(db, job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jobs/{job_id}/download/{format_id}")
async def download_format(
    job_id: str,
    format_id: str,
    request: Request,
    mode: Literal["auto", "direct", "proxy"] = Query(default="auto"),
    db: Session = Depends(get_db),
):
    try:
        target = media_service.get_download_target(db, job_id, format_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    use_direct = mode == "direct" or (mode == "auto" and _prefer_direct_in_auto(target))
    if use_direct:
        return RedirectResponse(
            url=str(target["download_url"]),
            status_code=307,
            headers={"X-LinkHarbor-Mode": "direct"},
        )

    client = httpx.AsyncClient(
        follow_redirects=True,
        timeout=None,
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=40, keepalive_expiry=30.0),
    )

    try:
        upstream_request = client.build_request(
            "GET",
            str(target["download_url"]),
            headers=_proxy_request_headers(request) if request is not None else None,
        )
        response = await client.send(upstream_request, stream=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        await client.aclose()
        raise HTTPException(status_code=502, detail=f"Failed to fetch media from source: {exc}") from exc

    filename = _build_filename(target.get("job_title"), target.get("extension"))
    media_type = str(target.get("mime_type") or response.headers.get("content-type") or "application/octet-stream")

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-LinkHarbor-Mode": "proxy",
    }

    content_length = response.headers.get("content-length")
    if content_length and content_length.isdigit():
        headers["Content-Length"] = content_length

    # Preserve range metadata so clients can resume and parallelize.
    content_range = response.headers.get("content-range")
    if content_range:
        headers["Content-Range"] = content_range
        headers["Accept-Ranges"] = "bytes"
    elif response.headers.get("accept-ranges"):
        headers["Accept-Ranges"] = response.headers["accept-ranges"]

    status_code = 206 if response.status_code == 206 else 200

    return StreamingResponse(
        response.aiter_bytes(4 * 1024 * 1024),
        media_type=media_type,
        headers=headers,
        status_code=status_code,
        background=BackgroundTask(_close_stream, response, client),
    )
