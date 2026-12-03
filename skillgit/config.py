"""Strict run configuration with Python 3.10 TOML compatibility."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from skillgit.errors import ConfigurationError
from skillgit.utils import redact_mapping


@dataclass(frozen=True, slots=True)
class RunSettings:
    name: str
    seed: int
    output_dir: Path


@dataclass(frozen=True, slots=True)
class DataSettings:
    train: Path
    validation: Path
    test: Path
    initial_skill: Path
    num_clients: int
    partition_key: str = "type"


@dataclass(frozen=True, slots=True)
class ProtocolSettings:
    max_rounds: int = 12
    stop_after_consecutive_rejections: int = 2
    participation_rate: float = 0.3
    edit_budget_start: int = 4
    edit_budget_end: int = 2
    max_document_tokens: int = 4000
    max_experience_entries: int = 120
    privacy_max_attempts: int = 2
    validation_tolerance: float = 1e-12
    train_items_per_round: int = 8


@dataclass(frozen=True, slots=True)
class BackendSettings:
    kind: str = "demo"
    model: str = "demo"
    base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "SKILLGIT_API_KEY"
    timeout_s: float = 60.0
    max_retries: int = 2
    temperature: float = 0.0
    max_output_tokens: int = 2048
    token_limit_field: str = "max_tokens"
    privacy_mode: str = "literal"


@dataclass(frozen=True, slots=True)
class RunConfig:
    run: RunSettings
    data: DataSettings
    protocol: ProtocolSettings
    backend: BackendSettings
    source_path: Path

    def public_dict(self) -> dict[str, Any]:
        value = {
            "run": asdict(self.run),
            "data": asdict(self.data),
            "protocol": asdict(self.protocol),
            "backend": asdict(self.backend),
        }
        value["run"]["output_dir"] = str(self.run.output_dir)
        for key in ("train", "validation", "test", "initial_skill"):
            value["data"][key] = str(getattr(self.data, key))
        return redact_mapping(value)


_ALLOWED = {
    "run": {"name", "seed", "output_dir"},
    "data": {
        "train",
        "validation",
        "test",
        "initial_skill",
        "num_clients",
        "partition_key",
    },
    "protocol": {
        "max_rounds",
        "stop_after_consecutive_rejections",
        "participation_rate",
        "edit_budget_start",
        "edit_budget_end",
        "max_document_tokens",
        "max_experience_entries",
        "privacy_max_attempts",
        "validation_tolerance",
        "train_items_per_round",
    },
    "backend": {
        "kind",
        "model",
        "base_url",
        "api_key_env",
        "timeout_s",
        "max_retries",
        "temperature",
        "max_output_tokens",
        "token_limit_field",
        "privacy_mode",
    },
}


def _read_mapping(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigurationError(f"configuration file does not exist: {path}")
    suffix = path.suffix.lower()
    try:
        if suffix == ".toml":
            with path.open("rb") as stream:
                value = tomllib.load(stream)
        elif suffix == ".json":
            with path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        elif suffix in {".yaml", ".yml"}:
            raise ConfigurationError(
                "YAML is not enabled in the dependency-free core; use TOML or JSON"
            )
        else:
            raise ConfigurationError("configuration must end in .toml or .json")
    except (OSError, ValueError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigurationError(f"cannot read configuration {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigurationError("configuration root must be a mapping")
    return value


def _checked_section(
    raw: dict[str, Any],
    section: str,
    *,
    required: bool,
) -> dict[str, Any]:
    value = raw.get(section)
    if value is None and not required:
        return {}
    if not isinstance(value, dict):
        raise ConfigurationError(f"[{section}] section is required and must be a mapping")
    unknown = set(value) - _ALLOWED[section]
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ConfigurationError(f"unknown key(s) in [{section}]: {names}")
    return value


def _path(base: Path, value: Any, *, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{label} must be a non-empty path string")
    path = Path(value).expanduser()
    return (path if path.is_absolute() else base / path).resolve()


def _integer(value: Any, *, label: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ConfigurationError(f"{label} must be an integer >= {minimum}")
    return value


def _number(value: Any, *, label: str, minimum: float, maximum: float) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ConfigurationError(f"{label} must be numeric")
    converted = float(value)
    if not minimum <= converted <= maximum:
        raise ConfigurationError(f"{label} must be between {minimum} and {maximum}")
    return converted


def _text(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{label} must be a non-empty string")
    return value.strip()


def load_config(path: str | Path) -> RunConfig:
    source_path = Path(path).expanduser().resolve()
    raw = _read_mapping(source_path)
    root_unknown = set(raw) - set(_ALLOWED)
    if root_unknown:
        raise ConfigurationError(f"unknown configuration section(s): {', '.join(sorted(root_unknown))}")
    run_raw = _checked_section(raw, "run", required=True)
    data_raw = _checked_section(raw, "data", required=True)
    protocol_raw = _checked_section(raw, "protocol", required=False)
    backend_raw = _checked_section(raw, "backend", required=False)
    base = source_path.parent

    required_data = ("train", "validation", "test", "initial_skill", "num_clients")
    missing = [key for key in required_data if key not in data_raw]
    if missing:
        raise ConfigurationError(f"missing [data] key(s): {', '.join(missing)}")
    required_run = ("name", "output_dir")
    missing_run = [key for key in required_run if key not in run_raw]
    if missing_run:
        raise ConfigurationError(f"missing [run] key(s): {', '.join(missing_run)}")

    run = RunSettings(
        name=_text(run_raw["name"], label="run.name"),
        seed=_integer(run_raw.get("seed", 7), label="run.seed"),
        output_dir=_path(base, run_raw["output_dir"], label="run.output_dir"),
    )
    data = DataSettings(
        train=_path(base, data_raw["train"], label="data.train"),
        validation=_path(base, data_raw["validation"], label="data.validation"),
        test=_path(base, data_raw["test"], label="data.test"),
        initial_skill=_path(base, data_raw["initial_skill"], label="data.initial_skill"),
        num_clients=_integer(data_raw["num_clients"], label="data.num_clients", minimum=1),
        partition_key=_text(data_raw.get("partition_key", "type"), label="data.partition_key"),
    )
    protocol_defaults = ProtocolSettings()
    protocol = ProtocolSettings(
        max_rounds=_integer(
            protocol_raw.get("max_rounds", protocol_defaults.max_rounds),
            label="protocol.max_rounds",
            minimum=1,
        ),
        stop_after_consecutive_rejections=_integer(
            protocol_raw.get(
                "stop_after_consecutive_rejections",
                protocol_defaults.stop_after_consecutive_rejections,
            ),
            label="protocol.stop_after_consecutive_rejections",
            minimum=1,
        ),
        participation_rate=_number(
            protocol_raw.get("participation_rate", protocol_defaults.participation_rate),
            label="protocol.participation_rate",
            minimum=0.0,
            maximum=1.0,
        ),
        edit_budget_start=_integer(
            protocol_raw.get("edit_budget_start", protocol_defaults.edit_budget_start),
            label="protocol.edit_budget_start",
        ),
        edit_budget_end=_integer(
            protocol_raw.get("edit_budget_end", protocol_defaults.edit_budget_end),
            label="protocol.edit_budget_end",
        ),
        max_document_tokens=_integer(
            protocol_raw.get("max_document_tokens", protocol_defaults.max_document_tokens),
            label="protocol.max_document_tokens",
            minimum=1,
        ),
        max_experience_entries=_integer(
            protocol_raw.get("max_experience_entries", protocol_defaults.max_experience_entries),
            label="protocol.max_experience_entries",
            minimum=1,
        ),
        privacy_max_attempts=_integer(
            protocol_raw.get("privacy_max_attempts", protocol_defaults.privacy_max_attempts),
            label="protocol.privacy_max_attempts",
            minimum=1,
        ),
        validation_tolerance=_number(
            protocol_raw.get("validation_tolerance", protocol_defaults.validation_tolerance),
            label="protocol.validation_tolerance",
            minimum=0.0,
            maximum=0.1,
        ),
        train_items_per_round=_integer(
            protocol_raw.get(
                "train_items_per_round",
                protocol_defaults.train_items_per_round,
            ),
            label="protocol.train_items_per_round",
            minimum=1,
        ),
    )
    backend_defaults = BackendSettings()
    backend = BackendSettings(
        kind=_text(backend_raw.get("kind", backend_defaults.kind), label="backend.kind").lower(),
        model=_text(backend_raw.get("model", backend_defaults.model), label="backend.model"),
        base_url=_text(
            backend_raw.get("base_url", backend_defaults.base_url),
            label="backend.base_url",
        ).rstrip("/"),
        api_key_env=_text(
            backend_raw.get("api_key_env", backend_defaults.api_key_env),
            label="backend.api_key_env",
        ),
        timeout_s=_number(
            backend_raw.get("timeout_s", backend_defaults.timeout_s),
            label="backend.timeout_s",
            minimum=1.0,
            maximum=3600.0,
        ),
        max_retries=_integer(
            backend_raw.get("max_retries", backend_defaults.max_retries),
            label="backend.max_retries",
        ),
        temperature=_number(
            backend_raw.get("temperature", backend_defaults.temperature),
            label="backend.temperature",
            minimum=0.0,
            maximum=2.0,
        ),
        max_output_tokens=_integer(
            backend_raw.get("max_output_tokens", backend_defaults.max_output_tokens),
            label="backend.max_output_tokens",
            minimum=1,
        ),
        token_limit_field=_text(
            backend_raw.get("token_limit_field", backend_defaults.token_limit_field),
            label="backend.token_limit_field",
        ),
        privacy_mode=_text(
            backend_raw.get("privacy_mode", backend_defaults.privacy_mode),
            label="backend.privacy_mode",
        ).lower(),
    )

    if protocol.participation_rate == 0:
        raise ConfigurationError("protocol.participation_rate must be greater than zero")
    if protocol.edit_budget_end > protocol.edit_budget_start:
        raise ConfigurationError("protocol.edit_budget_end cannot exceed edit_budget_start")
    if backend.kind not in {"demo", "openai_compatible", "openai-compatible"}:
        raise ConfigurationError(
            "backend.kind must be 'demo' or 'openai_compatible' in this release"
        )
    if backend.privacy_mode not in {"literal", "model"}:
        raise ConfigurationError("backend.privacy_mode must be 'literal' or 'model'")
    if backend.token_limit_field not in {"max_tokens", "max_completion_tokens"}:
        raise ConfigurationError(
            "backend.token_limit_field must be 'max_tokens' or 'max_completion_tokens'"
        )
    if backend.kind != "demo" and not os.environ.get(backend.api_key_env):
        # Configuration validation still succeeds; check-config reports this
        # explicitly so offline inspection does not require a credential.
        pass

    return RunConfig(
        run=run,
        data=data,
        protocol=protocol,
        backend=backend,
        source_path=source_path,
    )


def config_health(config: RunConfig, *, require_data: bool = False) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for label, path in {
        "train": config.data.train,
        "validation": config.data.validation,
        "test": config.data.test,
        "initial_skill": config.data.initial_skill,
    }.items():
        checks.append(
            {
                "name": f"path:{label}",
                "ok": path.exists(),
                "detail": str(path),
            }
        )
    credential_ok = config.backend.kind == "demo" or bool(
        os.environ.get(config.backend.api_key_env)
    )
    checks.append(
        {
            "name": "backend-credential",
            "ok": credential_ok,
            "detail": (
                "demo backend needs no credential"
                if config.backend.kind == "demo"
                else f"set {config.backend.api_key_env}"
            ),
        }
    )
    if config.backend.kind != "demo":
        from urllib.parse import urlparse

        parsed = urlparse(config.backend.base_url)
        loopback = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        endpoint_ok = parsed.scheme == "https" or (parsed.scheme == "http" and loopback)
        if not endpoint_ok:
            checks.append(
                {
                    "name": "backend-endpoint-security",
                    "ok": False,
                    "detail": "authenticated model endpoints must use HTTPS unless loopback",
                }
            )
    if require_data:
        from skillgit.datasets import load_and_validate_splits, partition_non_iid

        try:
            train, validation, _ = load_and_validate_splits(
                config.data.train,
                config.data.validation,
                config.data.test,
            )
            partition_non_iid(
                train,
                num_clients=config.data.num_clients,
                seed=config.run.seed,
                partition_key=config.data.partition_key,
            )
            partition_non_iid(
                validation,
                num_clients=config.data.num_clients,
                seed=config.run.seed + 1009,
                partition_key=config.data.partition_key,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as a health check
            checks.append({"name": "dataset-integrity", "ok": False, "detail": str(exc)})
        else:
            checks.append(
                {
                    "name": "dataset-integrity",
                    "ok": True,
                    "detail": "splits are disjoint and both client partitions are non-empty",
                }
            )
    return {
        "ok": all(item["ok"] for item in checks),
        "config": str(config.source_path),
        "checks": checks,
    }
