"""Small standard-library utilities shared by the federation runtime."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from skillgit.errors import ModelError

_SECRET_SUFFIXES = ("api_key", "token", "secret", "password")
_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


def canonical_json(value: Any) -> str:
    """Serialize a JSON-compatible value with stable key ordering."""

    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def sha256_value(value: Any) -> str:
    return sha256_text(canonical_json(value))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_text(value: str) -> str:
    """Normalize whitespace for identity and deduplication, not display."""

    return " ".join(value.replace("\r\n", "\n").replace("\r", "\n").split())


def estimate_tokens(value: str) -> int:
    """Conservative dependency-free token estimate used for the document ceiling.

    Real tokenizers differ by provider. The estimate intentionally avoids
    pretending to be an exact provider count; callers may inject a stricter
    token counter in production.
    """

    if not value:
        return 0
    return max(1, math.ceil(len(value.encode("utf-8")) / 4))


def atomic_write_text(path: Path, text: str) -> None:
    """Replace a text file atomically on the same filesystem."""

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def append_jsonl(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = canonical_json(value) + "\n"
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())


def redact_mapping(value: Any) -> Any:
    """Recursively mask likely secrets before persisting configuration."""

    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            lowered = key_text.lower()
            if lowered.endswith(_SECRET_SUFFIXES) and item:
                result[key_text] = "***REDACTED***"
            else:
                result[key_text] = redact_mapping(item)
        return result
    if isinstance(value, list):
        return [redact_mapping(item) for item in value]
    if isinstance(value, tuple):
        return [redact_mapping(item) for item in value]
    return value


def _matching_json_end(text: str, start: int) -> int | None:
    opening = text[start]
    closing = "}" if opening == "{" else "]"
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        character = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character == opening:
            depth += 1
        elif character == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def parse_json_object(text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from a chatty model response."""

    candidates: list[str] = []
    candidates.extend(match.group(1).strip() for match in _JSON_FENCE.finditer(text))
    candidates.append(text.strip())
    for candidate in candidates:
        for start, character in enumerate(candidate):
            if character != "{":
                continue
            end = _matching_json_end(candidate, start)
            if end is None:
                continue
            try:
                value = json.loads(candidate[start : end + 1])
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(value, dict):
                return value
    raise ModelError("model response did not contain a valid JSON object")


def require_finite_score(value: float, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{label} must be numeric")
    converted = float(value)
    if not math.isfinite(converted):
        raise ValueError(f"{label} must be finite")
    return converted
