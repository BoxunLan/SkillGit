"""OpenAI-compatible chat transport using only the standard library."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlparse

from skillgit.backends.base import ChatMessage
from skillgit.errors import ModelError

_ResponseReader = Callable[[urllib.request.Request, float], bytes]


def _default_reader(request: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.read()


class OpenAICompatibleBackend:
    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        api_key: str,
        timeout_s: float = 60.0,
        max_retries: int = 2,
        temperature: float = 0.0,
        max_output_tokens: int = 2048,
        token_limit_field: str = "max_tokens",
        reader: _ResponseReader | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not model or not base_url or not api_key:
            raise ModelError("model, base_url, and api_key are required")
        if max_retries < 0 or max_output_tokens < 1:
            raise ModelError("invalid retry or output-token setting")
        if token_limit_field not in {"max_tokens", "max_completion_tokens"}:
            raise ModelError("invalid token_limit_field")
        parsed = urlparse(base_url)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ModelError("authenticated model endpoints require HTTPS unless loopback")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.token_limit_field = token_limit_field
        self._reader = reader or _default_reader
        self._sleep = sleep

    @classmethod
    def from_environment(
        cls,
        *,
        model: str,
        base_url: str,
        api_key_env: str,
        **kwargs: Any,
    ) -> OpenAICompatibleBackend:
        api_key = os.environ.get(api_key_env, "")
        if not api_key:
            raise ModelError(f"environment variable {api_key_env} is not set")
        return cls(model=model, base_url=base_url, api_key=api_key, **kwargs)

    def _safe_error(self, text: str) -> str:
        return text.replace(self._api_key, "***REDACTED***")[:2000]

    def complete(self, messages: Sequence[ChatMessage], *, role: str) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": item.role, "content": item.content} for item in messages],
            "temperature": self.temperature,
            self.token_limit_field: self.max_output_tokens,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=data,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "skillgit/0.1",
            },
            method="POST",
        )
        for attempt in range(self.max_retries + 1):
            try:
                raw = self._reader(request, self.timeout_s)
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                if exc.code in {408, 409, 429, 500, 502, 503, 504} and attempt < self.max_retries:
                    self._sleep(min(2**attempt, 8))
                    continue
                raise ModelError(
                    f"{role} request failed with HTTP {exc.code}: {self._safe_error(body)}"
                ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.max_retries:
                    self._sleep(min(2**attempt, 8))
                    continue
                raise ModelError(f"{role} request failed: {self._safe_error(str(exc))}") from exc
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ModelError(f"{role} response was not JSON") from exc
            try:
                content = value["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise ModelError(f"{role} response is missing choices[0].message.content") from exc
            if isinstance(content, list):
                content = "".join(
                    item.get("text", "") for item in content if isinstance(item, dict)
                )
            if not isinstance(content, str) or not content.strip():
                raise ModelError(f"{role} response was empty")
            return content
        raise AssertionError("retry loop exhausted")
