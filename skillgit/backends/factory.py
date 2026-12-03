"""Backend construction from validated run configuration."""

from __future__ import annotations

from skillgit.backends.base import CallableBackend, ModelBackend
from skillgit.backends.openai_compatible import OpenAICompatibleBackend
from skillgit.config import BackendSettings
from skillgit.errors import ConfigurationError


def build_backend(settings: BackendSettings) -> ModelBackend:
    kind = settings.kind.replace("-", "_")
    if kind == "openai_compatible":
        return OpenAICompatibleBackend.from_environment(
            model=settings.model,
            base_url=settings.base_url,
            api_key_env=settings.api_key_env,
            timeout_s=settings.timeout_s,
            max_retries=settings.max_retries,
            temperature=settings.temperature,
            max_output_tokens=settings.max_output_tokens,
            token_limit_field=settings.token_limit_field,
        )
    if kind == "demo":
        def demo_response(messages, role: str) -> str:  # type: ignore[no-untyped-def]
            return '{"message":"demo backend response"}'

        return CallableBackend(demo_response)
    raise ConfigurationError(f"unsupported backend kind: {settings.kind}")
