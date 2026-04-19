from __future__ import annotations

from app.providers.base import UnsupportedMediaError
from app.providers.direct import DirectUrlProvider
from app.providers.ytdlp import YtDlpProvider


class ProviderRegistry:
    def __init__(self) -> None:
        self.providers = [DirectUrlProvider(), YtDlpProvider()]

    async def analyze(self, url: str):
        matched = [provider for provider in self.providers if provider.can_handle(url)]
        fallback = [provider for provider in self.providers if provider not in matched]
        errors: list[str] = []

        for provider in [*matched, *fallback]:
            try:
                return await provider.analyze(url)
            except UnsupportedMediaError as exc:
                errors.append(str(exc))
            except Exception as exc:
                errors.append(f"{provider.name}: {exc}")

        message = errors[0] if errors else "This link is not supported yet."
        raise UnsupportedMediaError(message)


provider_registry = ProviderRegistry()
