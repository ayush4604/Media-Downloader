from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str
    app_env: str
    debug: bool
    database_url: str
    request_timeout_seconds: float
    ytdlp_cookies_path: str | None
    allowed_origins: tuple[str, ...]
    base_dir: Path
    static_dir: Path
    templates_dir: Path
    download_dir: Path


def load_settings() -> Settings:
    allowed_origins = tuple(
        origin.strip()
        for origin in os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    )

    return Settings(
        app_name=os.getenv("APP_NAME", "LinkHarbor"),
        app_env=os.getenv("APP_ENV", "development"),
        debug=_as_bool(os.getenv("APP_DEBUG"), True),
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5432/linkharbor",
        ),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "12")),
        ytdlp_cookies_path=os.getenv("YTDLP_COOKIES_PATH"),
        allowed_origins=allowed_origins,
        base_dir=BASE_DIR,
        static_dir=BASE_DIR / "app" / "static",
        templates_dir=BASE_DIR / "app" / "templates",
        download_dir=BASE_DIR / "app" / "downloads",
    )


settings = load_settings()
