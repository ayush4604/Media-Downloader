from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import DownloadJob, MediaFormat
from app.providers.base import UnsupportedMediaError
from app.schemas.media import MediaFormatResponse, MediaJobResponse
from app.services.provider_registry import provider_registry


class MediaService:
    async def analyze(self, db: Session, url: str) -> MediaJobResponse:
        result = await provider_registry.analyze(url)
        if not result.formats:
            raise UnsupportedMediaError("No downloadable formats were found for this link.")

        job = DownloadJob(
            original_url=url,
            source_name=result.source_name,
            media_type=result.media_type,
            title=result.title,
            thumbnail_url=result.thumbnail_url,
            duration_seconds=result.duration_seconds,
            status="ready",
        )
        db.add(job)
        db.flush()

        for item in result.formats:
            db.add(
                MediaFormat(
                    job_id=job.id,
                    format_code=item.format_code,
                    label=item.label,
                    extension=item.extension,
                    quality=item.quality,
                    resolution=item.resolution,
                    filesize_bytes=item.filesize_bytes,
                    mime_type=item.mime_type,
                    has_audio=item.has_audio,
                    has_video=item.has_video,
                    is_original=item.is_original,
                    download_url=item.download_url,
                    extra_data=item.extra_data,
                )
            )

        db.commit()
        return self.get_job(db, job.id)

    def list_recent_jobs(self, db: Session, limit: int = 6) -> list[MediaJobResponse]:
        statement = (
            select(DownloadJob)
            .options(selectinload(DownloadJob.formats))
            .order_by(DownloadJob.created_at.desc())
            .limit(limit)
        )
        jobs = db.execute(statement).scalars().unique().all()
        return [self._serialize_job(job) for job in jobs]

    def get_job(self, db: Session, job_id: str) -> MediaJobResponse:
        statement = (
            select(DownloadJob)
            .options(selectinload(DownloadJob.formats))
            .where(DownloadJob.id == job_id)
        )
        job = db.execute(statement).scalar_one_or_none()
        if job is None:
            raise ValueError("Job not found.")
        return self._serialize_job(job)

    def get_download_target(self, db: Session, job_id: str, format_id: str) -> dict[str, str | int | bool | None]:
        statement = select(MediaFormat).where(
            MediaFormat.id == format_id,
            MediaFormat.job_id == job_id,
        )
        media_format = db.execute(statement).scalar_one_or_none()
        if media_format is None:
            raise ValueError("Format not found.")
        if not media_format.download_url:
            raise ValueError("This format does not expose a downloadable URL yet.")

        job = db.execute(select(DownloadJob).where(DownloadJob.id == job_id)).scalar_one_or_none()
        if job is None:
            raise ValueError("Job not found.")

        return {
            "download_url": media_format.download_url,
            "mime_type": media_format.mime_type,
            "extension": media_format.extension,
            "format_code": media_format.format_code,
            "job_title": job.title,
            "filesize_bytes": media_format.filesize_bytes,
            "has_video": media_format.has_video,
            "has_audio": media_format.has_audio,
        }

    def _serialize_job(self, job: DownloadJob) -> MediaJobResponse:
        formats = sorted(
            job.formats,
            key=lambda item: (not item.is_original, not item.has_video, item.label.lower()),
        )

        return MediaJobResponse(
            id=job.id,
            original_url=job.original_url,
            source_name=job.source_name,
            media_type=job.media_type,
            title=job.title,
            thumbnail_url=job.thumbnail_url,
            duration_seconds=job.duration_seconds,
            status=job.status,
            error_message=job.error_message,
            created_at=job.created_at,
            formats=[self._serialize_format(item) for item in formats],
        )

    @staticmethod
    def _serialize_format(item: MediaFormat) -> MediaFormatResponse:
        return MediaFormatResponse(
            id=item.id,
            format_code=item.format_code,
            label=item.label,
            extension=item.extension,
            quality=item.quality,
            resolution=item.resolution,
            filesize_bytes=item.filesize_bytes,
            mime_type=item.mime_type,
            has_audio=item.has_audio,
            has_video=item.has_video,
            is_original=item.is_original,
        )


media_service = MediaService()
