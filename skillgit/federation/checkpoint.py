"""Crash-safe run state and public artifact persistence."""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skillgit import __version__
from skillgit.config import RunConfig
from skillgit.errors import ProtocolError, StateError, WorkspaceError
from skillgit.protocol import GlobalExperience, RoundResult, RunSummary
from skillgit.skill import SkillDocument
from skillgit.utils import (
    append_jsonl,
    read_json,
    sha256_file,
    sha256_value,
    utc_now,
    write_json,
)

CHECKPOINT_SCHEMA = 1
PROTOCOL_FORMAT = "skillgit-commit-v1"


def config_identity(config: RunConfig) -> str:
    public = config.public_dict()
    return sha256_value(
        {
            "run": {"name": public["run"]["name"], "seed": public["run"]["seed"]},
            "data": public["data"],
            "protocol": public["protocol"],
            "backend": public["backend"],
        }
    )


@dataclass(frozen=True, slots=True)
class TrainingState:
    config_hash: str
    run_name: str
    initial_document_hash: str
    document: SkillDocument
    experience: GlobalExperience
    initial_score: float
    current_score: float
    baseline_validation: dict[str, Any]
    next_round: int
    consecutive_rejections: int
    convergence_round: int | None
    status: str
    history: tuple[RoundResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": CHECKPOINT_SCHEMA,
            "protocol_format": PROTOCOL_FORMAT,
            "package_version": __version__,
            "config_hash": self.config_hash,
            "run_name": self.run_name,
            "initial_document_hash": self.initial_document_hash,
            "document": self.document.text,
            "document_hash": self.document.hash,
            "experience": self.experience.to_dict(),
            "initial_score": self.initial_score,
            "current_score": self.current_score,
            "baseline_validation": self.baseline_validation,
            "next_round": self.next_round,
            "consecutive_rejections": self.consecutive_rejections,
            "convergence_round": self.convergence_round,
            "status": self.status,
            "history": [item.to_dict() for item in self.history],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TrainingState:
        if value.get("schema_version") != CHECKPOINT_SCHEMA:
            raise StateError("unsupported checkpoint schema")
        if value.get("protocol_format") != PROTOCOL_FORMAT:
            raise StateError("checkpoint protocol format does not match this release")
        try:
            document = SkillDocument(str(value["document"]))
            if document.hash != value["document_hash"]:
                raise StateError("checkpoint document hash is inconsistent")
            return cls(
                config_hash=str(value["config_hash"]),
                run_name=str(value["run_name"]),
                initial_document_hash=str(value["initial_document_hash"]),
                document=document,
                experience=GlobalExperience.from_dict(value["experience"]),
                initial_score=float(value["initial_score"]),
                current_score=float(value["current_score"]),
                baseline_validation=dict(value.get("baseline_validation", {})),
                next_round=int(value["next_round"]),
                consecutive_rejections=int(value["consecutive_rejections"]),
                convergence_round=(
                    None if value.get("convergence_round") is None else int(value["convergence_round"])
                ),
                status=str(value["status"]),
                history=tuple(RoundResult.from_dict(item) for item in value.get("history", [])),
            )
        except (KeyError, TypeError, ValueError, ProtocolError) as exc:
            if isinstance(exc, StateError):
                raise
            raise StateError(f"invalid checkpoint: {exc}") from exc

    def summary(self) -> RunSummary:
        accepted = sum(item.action == "accept" for item in self.history)
        rejected = sum(item.action in {"reject", "size_reject"} for item in self.history)
        return RunSummary(
            run_name=self.run_name,
            total_rounds=len(self.history),
            accepted_rounds=accepted,
            rejected_rounds=rejected,
            convergence_round=self.convergence_round,
            initial_validation_score=self.initial_score,
            final_validation_score=self.current_score,
            published_document_hash=self.document.hash,
            history=self.history,
        )


class RunStore:
    def __init__(self, output_dir: Path, config: RunConfig) -> None:
        self.output_dir = output_dir.resolve()
        self.config = config
        self.state_path = self.output_dir / "state.json"
        self.evidence_path = self.output_dir / "evidence.jsonl"
        self.config_hash = config_identity(config)

    def _source_hashes(self) -> dict[str, str]:
        return {
            label: sha256_file(path)
            for label, path in {
                "train": self.config.data.train,
                "validation": self.config.data.validation,
                "test": self.config.data.test,
                "initial_skill": self.config.data.initial_skill,
            }.items()
        }

    def prepare(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if not self.output_dir.is_dir():
            raise WorkspaceError(f"output path is not a directory: {self.output_dir}")
        config_path = self.output_dir / "run_config.json"
        desired = self.config.public_dict()
        if config_path.exists():
            existing = read_json(config_path)
            if existing != desired:
                raise WorkspaceError(
                    "output directory contains a run with a different configuration; "
                    "choose a new output_dir"
                )
        else:
            write_json(config_path, desired)
        manifest_path = self.output_dir / "run_manifest.json"
        source_hashes = self._source_hashes()
        if manifest_path.exists():
            existing_manifest = read_json(manifest_path)
            if existing_manifest.get("source_sha256") != source_hashes:
                raise WorkspaceError(
                    "run input files changed after this checkpoint was created; "
                    "restore the original files or use a new output_dir"
                )
        else:
            write_json(
                manifest_path,
                {
                    "package_version": __version__,
                    "protocol_format": PROTOCOL_FORMAT,
                    "created_at": utc_now(),
                    "python": platform.python_version(),
                    "implementation": sys.implementation.name,
                    "config_hash": config_identity(self.config),
                    "source_sha256": source_hashes,
                },
            )

    def load(self) -> TrainingState | None:
        if not self.state_path.exists():
            return None
        try:
            raw = read_json(self.state_path)
        except Exception as exc:  # noqa: BLE001
            raise StateError(f"cannot read checkpoint: {exc}") from exc
        state = TrainingState.from_dict(raw)
        if state.config_hash != config_identity(self.config):
            raise StateError("checkpoint configuration does not match this run")
        write_json(self.output_dir / "summary.json", state.summary().to_dict())
        self._atomic_public_text(self.output_dir / "published_skill.md", state.document.text)
        self._atomic_public_text(
            self.output_dir / "global_experience.md",
            state.experience.render(),
        )
        return state

    def save(self, state: TrainingState) -> None:
        write_json(self.state_path, state.to_dict())
        write_json(self.output_dir / "summary.json", state.summary().to_dict())
        self._atomic_public_text(self.output_dir / "published_skill.md", state.document.text)
        self._atomic_public_text(
            self.output_dir / "global_experience.md",
            state.experience.render(),
        )

    def reset_evidence(self) -> None:
        if self.evidence_path.exists():
            raise WorkspaceError("refusing to overwrite an existing evidence ledger")
        append_jsonl(
            self.evidence_path,
            {
                "event": "run_started",
                "at": utc_now(),
                "package_version": __version__,
                "config_hash": config_identity(self.config),
            },
        )

    def append_event(self, value: dict[str, Any]) -> None:
        append_jsonl(self.evidence_path, {"at": utc_now(), **value})

    @staticmethod
    def _atomic_public_text(path: Path, text: str) -> None:
        from skillgit.utils import atomic_write_text

        atomic_write_text(path, text if text.endswith("\n") else text + "\n")
