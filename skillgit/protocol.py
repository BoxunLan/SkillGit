"""Immutable records exchanged by SkillGit clients and the server."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from skillgit.errors import ProtocolError
from skillgit.utils import (
    canonical_json,
    normalize_text,
    require_finite_score,
    sha256_value,
)

_EDIT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


class EditOperation(str, Enum):
    APPEND = "append"
    INSERT_AFTER = "insert-after"
    REPLACE = "replace"

    @classmethod
    def parse(cls, value: str) -> EditOperation:
        normalized = value.strip().lower().replace("_", "-")
        if normalized == "insert":
            normalized = "insert-after"
        try:
            return cls(normalized)
        except ValueError as exc:
            raise ProtocolError(
                f"unsupported edit operation {value!r}; expected append, insert-after, or replace"
            ) from exc


class Disposition(str, Enum):
    KEEP = "keep"
    DEDUPLICATE = "deduplicate"
    PROMOTE = "promote"
    REJECT = "reject"


@dataclass(frozen=True, slots=True)
class Edit:
    """One bounded change to a named rule.

    ``append`` uses the new rule name as ``target``. ``insert-after`` and
    ``replace`` use an existing rule name as ``target``.
    """

    edit_id: str
    operation: EditOperation
    target: str
    content: str
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _EDIT_ID.fullmatch(self.edit_id):
            raise ProtocolError(f"invalid edit id: {self.edit_id!r}")
        if not self.target.strip():
            raise ProtocolError("edit target must not be empty")
        if not self.content.strip():
            raise ProtocolError("edit content must not be empty")
        if any(not item.strip() for item in self.evidence):
            raise ProtocolError("edit evidence entries must not be empty")

    def semantic_key(self, parent_hash: str) -> str:
        return sha256_value(
            {
                "parent": parent_hash,
                "operation": self.operation.value,
                "target": normalize_text(self.target),
                "content": normalize_text(self.content),
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "edit_id": self.edit_id,
            "operation": self.operation.value,
            "target": self.target,
            "content": self.content,
            "evidence": list(self.evidence),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Edit:
        try:
            return cls(
                edit_id=str(value["edit_id"]),
                operation=EditOperation.parse(str(value["operation"])),
                target=str(value["target"]),
                content=str(value["content"]),
                evidence=tuple(str(item) for item in value.get("evidence", [])),
            )
        except (KeyError, TypeError) as exc:
            raise ProtocolError(f"invalid edit record: {exc}") from exc


def build_edit(
    operation: str | EditOperation,
    target: str,
    content: str,
    evidence: list[str] | tuple[str, ...] = (),
    edit_id: str | None = None,
) -> Edit:
    parsed_operation = EditOperation.parse(operation) if isinstance(operation, str) else operation
    identity = edit_id or sha256_value(
        {
            "operation": parsed_operation.value,
            "target": normalize_text(target),
            "content": normalize_text(content),
        }
    )[:20]
    return Edit(
        edit_id=identity,
        operation=parsed_operation,
        target=target,
        content=content,
        evidence=tuple(evidence),
    )


@dataclass(frozen=True, slots=True)
class LocalExperience:
    summary: str
    failure_patterns: tuple[str, ...] = ()
    expected_effect: str = ""

    def __post_init__(self) -> None:
        if not self.summary.strip() and not any(item.strip() for item in self.failure_patterns):
            raise ProtocolError("local experience must contain a summary or failure pattern")

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "failure_patterns": list(self.failure_patterns),
            "expected_effect": self.expected_effect,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> LocalExperience:
        try:
            return cls(
                summary=str(value.get("summary", "")),
                failure_patterns=tuple(str(item) for item in value.get("failure_patterns", [])),
                expected_effect=str(value.get("expected_effect", "")),
            )
        except TypeError as exc:
            raise ProtocolError(f"invalid local experience: {exc}") from exc


@dataclass(frozen=True, slots=True)
class ExecutionEvidence:
    task_id: str
    prompt: str
    response: str
    success: bool
    feedback: str

    def for_optimizer(self) -> str:
        result = "success" if self.success else "incorrect"
        return (
            f"Task {self.task_id}: {self.prompt}\n"
            f"Response: {self.response}\n"
            f"Outcome: {result}\n"
            f"Feedback: {self.feedback}"
        )


@dataclass(frozen=True, slots=True)
class Commit:
    parent_hash: str
    client_id: str
    dataset_hash: str
    round_index: int
    edits: tuple[Edit, ...]
    experience: LocalExperience
    provenance_id: str
    semantic_key: str

    def __post_init__(self) -> None:
        if self.round_index < 0:
            raise ProtocolError("round index must be non-negative")
        if not self.client_id.strip():
            raise ProtocolError("client id must not be empty")
        if not self.parent_hash or not self.dataset_hash:
            raise ProtocolError("commit hashes must not be empty")
        edit_ids = [edit.edit_id for edit in self.edits]
        if len(edit_ids) != len(set(edit_ids)):
            raise ProtocolError("edit ids must be unique within a commit")

    def payload_dict(self) -> dict[str, Any]:
        return {
            "parent_hash": self.parent_hash,
            "client_id": self.client_id,
            "dataset_hash": self.dataset_hash,
            "round_index": self.round_index,
            "edits": [edit.to_dict() for edit in self.edits],
            "experience": self.experience.to_dict(),
        }

    def transmission_dict(self) -> dict[str, Any]:
        return {
            **self.payload_dict(),
            "provenance_id": self.provenance_id,
            "semantic_key": self.semantic_key,
        }

    def canonical_payload(self) -> str:
        return canonical_json(self.payload_dict())

    def to_dict(self) -> dict[str, Any]:
        return self.transmission_dict()

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Commit:
        try:
            return cls(
                parent_hash=str(value["parent_hash"]),
                client_id=str(value["client_id"]),
                dataset_hash=str(value["dataset_hash"]),
                round_index=int(value["round_index"]),
                edits=tuple(Edit.from_dict(item) for item in value.get("edits", [])),
                experience=LocalExperience.from_dict(value["experience"]),
                provenance_id=str(value["provenance_id"]),
                semantic_key=str(value["semantic_key"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"invalid commit record: {exc}") from exc

    @classmethod
    def create(
        cls,
        *,
        parent_hash: str,
        client_id: str,
        dataset_hash: str,
        round_index: int,
        edits: list[Edit] | tuple[Edit, ...],
        experience: LocalExperience,
    ) -> Commit:
        edit_tuple = tuple(edits)
        payload = {
            "parent_hash": parent_hash,
            "client_id": client_id,
            "dataset_hash": dataset_hash,
            "round_index": round_index,
            "edits": [edit.to_dict() for edit in edit_tuple],
            "experience": experience.to_dict(),
        }
        payload_hash = sha256_value(payload)
        provenance_id = sha256_value(
            {
                "parent_hash": parent_hash,
                "client_id": client_id,
                "dataset_hash": dataset_hash,
                "round_index": round_index,
                "payload_hash": payload_hash,
            }
        )
        semantic_key = sha256_value(
            {
                "parent_hash": parent_hash,
                "edit_keys": sorted(edit.semantic_key(parent_hash) for edit in edit_tuple),
            }
        )
        return cls(
            parent_hash=parent_hash,
            client_id=client_id,
            dataset_hash=dataset_hash,
            round_index=round_index,
            edits=edit_tuple,
            experience=experience,
            provenance_id=provenance_id,
            semantic_key=semantic_key,
        )

    def verify(self) -> None:
        rebuilt = Commit.create(
            parent_hash=self.parent_hash,
            client_id=self.client_id,
            dataset_hash=self.dataset_hash,
            round_index=self.round_index,
            edits=self.edits,
            experience=self.experience,
        )
        if rebuilt.provenance_id != self.provenance_id or rebuilt.semantic_key != self.semantic_key:
            raise ProtocolError("commit identity does not match its payload")


@dataclass(frozen=True, slots=True)
class DispositionRecord:
    client_id: str
    edit_id: str
    disposition: Disposition
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "client_id": self.client_id,
            "edit_id": self.edit_id,
            "disposition": self.disposition.value,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> DispositionRecord:
        try:
            return cls(
                client_id=str(value["client_id"]),
                edit_id=str(value["edit_id"]),
                disposition=Disposition(str(value["disposition"])),
                reason=str(value.get("reason", "")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"invalid disposition record: {exc}") from exc


@dataclass(frozen=True, slots=True)
class MergeApplication:
    document: str
    dispositions: tuple[DispositionRecord, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "document": self.document,
            "dispositions": [record.to_dict() for record in self.dispositions],
        }


@dataclass(frozen=True, slots=True)
class ValidatorReport:
    client_id: str
    item_count: int
    success_count: int

    def __post_init__(self) -> None:
        if self.item_count < 0 or self.success_count < 0:
            raise ProtocolError("validation counts must be non-negative")
        if self.success_count > self.item_count:
            raise ProtocolError("validation successes cannot exceed item count")

    @property
    def score(self) -> float:
        return self.success_count / self.item_count if self.item_count else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "client_id": self.client_id,
            "item_count": self.item_count,
            "success_count": self.success_count,
            "score": self.score,
        }


@dataclass(frozen=True, slots=True)
class PopulationScore:
    success_count: int
    item_count: int
    client_reports: tuple[ValidatorReport, ...]

    def __post_init__(self) -> None:
        if self.item_count <= 0:
            raise ProtocolError("population validation union must not be empty")
        require_finite_score(self.value, "population score")

    @property
    def value(self) -> float:
        return self.success_count / self.item_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.value,
            "success_count": self.success_count,
            "item_count": self.item_count,
            "clients": [report.to_dict() for report in self.client_reports],
        }


@dataclass(frozen=True, slots=True)
class ExperienceEntry:
    kind: str
    text: str
    source_clients: tuple[str, ...]
    round_index: int

    def __post_init__(self) -> None:
        if not self.kind.strip() or not self.text.strip():
            raise ProtocolError("experience kind and text must not be empty")
        if self.round_index < 0:
            raise ProtocolError("experience round must be non-negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "text": self.text,
            "source_clients": list(self.source_clients),
            "round_index": self.round_index,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ExperienceEntry:
        try:
            return cls(
                kind=str(value["kind"]),
                text=str(value["text"]),
                source_clients=tuple(str(item) for item in value.get("source_clients", [])),
                round_index=int(value["round_index"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"invalid experience entry: {exc}") from exc


@dataclass(frozen=True, slots=True)
class GlobalExperience:
    entries: tuple[ExperienceEntry, ...] = ()
    omitted_duplicates: int = 0

    @classmethod
    def from_commits(
        cls,
        current: GlobalExperience,
        commits: list[Commit] | tuple[Commit, ...],
        *,
        round_index: int,
        max_entries: int,
    ) -> GlobalExperience:
        if max_entries < 1:
            raise ProtocolError("global experience entry ceiling must be positive")
        entries = list(current.entries)
        seen = {normalize_text(entry.text).casefold() for entry in entries}
        omitted = current.omitted_duplicates
        ordered_commits = sorted(commits, key=lambda item: (item.semantic_key, item.client_id))
        for commit in ordered_commits:
            proposed: list[tuple[str, str]] = [
                ("failure-pattern", pattern) for pattern in commit.experience.failure_patterns
            ]
            if commit.experience.summary.strip():
                proposed.append(("local-summary", commit.experience.summary))
            for kind, text in proposed:
                normalized = normalize_text(text)
                identity = normalized.casefold()
                if not normalized or identity in seen:
                    omitted += 1
                    continue
                if len(entries) >= max_entries:
                    omitted += 1
                    continue
                seen.add(identity)
                entries.append(
                    ExperienceEntry(
                        kind=kind,
                        text=normalized,
                        source_clients=(commit.client_id,),
                        round_index=round_index,
                    )
                )
        return cls(entries=tuple(entries), omitted_duplicates=omitted)

    def record_rejection(self, *, edit_keys: list[str], round_index: int, max_entries: int) -> GlobalExperience:
        entries = list(self.entries)
        seen = {normalize_text(entry.text).casefold() for entry in entries}
        omitted = self.omitted_duplicates
        for key in sorted(set(edit_keys)):
            text = f"Revision {key[:12]} was rejected by the population validation gate."
            identity = text.casefold()
            if identity in seen:
                omitted += 1
                continue
            if len(entries) >= max_entries:
                omitted += 1
                continue
            entries.append(
                ExperienceEntry(
                    kind="rejected-revision",
                    text=text,
                    source_clients=(),
                    round_index=round_index,
                )
            )
            seen.add(identity)
        return GlobalExperience(
            entries=tuple(entries),
            omitted_duplicates=omitted,
        )

    def render(self) -> str:
        lines = [
            "# Global Experience",
            "",
            "> Optimizer and merge context only. Never include this document in executor prompts.",
            "",
        ]
        if not self.entries:
            lines.extend(["_No entries yet._", ""])
        else:
            for entry in self.entries:
                clients = ", ".join(entry.source_clients) or "server"
                lines.append(f"## {entry.kind}")
                lines.append(f"- Round {entry.round_index}; sources: {clients}")
                lines.append(f"- {entry.text}")
                lines.append("")
        if self.omitted_duplicates:
            lines.extend([f"_Omitted duplicate/overflow entries: {self.omitted_duplicates}._", ""])
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entries": [entry.to_dict() for entry in self.entries],
            "omitted_duplicates": self.omitted_duplicates,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> GlobalExperience:
        return cls(
            entries=tuple(ExperienceEntry.from_dict(item) for item in value.get("entries", [])),
            omitted_duplicates=int(value.get("omitted_duplicates", 0)),
        )


@dataclass(frozen=True, slots=True)
class RoundResult:
    round_index: int
    participants: tuple[str, ...]
    submitted_commit_count: int
    privacy_rejected_count: int
    dispositions: tuple[DispositionRecord, ...]
    previous_document_hash: str
    candidate_hash: str | None
    published_hash: str
    previous_score: float
    candidate_score: float | None
    published_score: float
    action: str
    consecutive_rejections: int
    validation: dict[str, Any] | None = None
    merge_stats: dict[str, Any] | None = None
    protocol_rejections: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "round": self.round_index,
            "participants": list(self.participants),
            "submitted_commit_count": self.submitted_commit_count,
            "privacy_rejected_count": self.privacy_rejected_count,
            "dispositions": [item.to_dict() for item in self.dispositions],
            "previous_document_hash": self.previous_document_hash,
            "candidate_hash": self.candidate_hash,
            "published_hash": self.published_hash,
            "previous_score": self.previous_score,
            "candidate_score": self.candidate_score,
            "published_score": self.published_score,
            "action": self.action,
            "consecutive_rejections": self.consecutive_rejections,
            "validation": self.validation,
            "merge_stats": self.merge_stats,
            "protocol_rejections": list(self.protocol_rejections),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> RoundResult:
        try:
            return cls(
                round_index=int(value["round"]),
                participants=tuple(str(item) for item in value.get("participants", [])),
                submitted_commit_count=int(value.get("submitted_commit_count", 0)),
                privacy_rejected_count=int(value.get("privacy_rejected_count", 0)),
                dispositions=tuple(
                    DispositionRecord.from_dict(item) for item in value.get("dispositions", [])
                ),
                previous_document_hash=str(value["previous_document_hash"]),
                candidate_hash=(
                    None if value.get("candidate_hash") is None else str(value["candidate_hash"])
                ),
                published_hash=str(value["published_hash"]),
                previous_score=float(value["previous_score"]),
                candidate_score=(
                    None if value.get("candidate_score") is None else float(value["candidate_score"])
                ),
                published_score=float(value["published_score"]),
                action=str(value["action"]),
                consecutive_rejections=int(value.get("consecutive_rejections", 0)),
                validation=value.get("validation"),
                merge_stats=value.get("merge_stats"),
                protocol_rejections=tuple(
                    str(item) for item in value.get("protocol_rejections", [])
                ),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError(f"invalid round record: {exc}") from exc


@dataclass(frozen=True, slots=True)
class RunSummary:
    run_name: str
    total_rounds: int
    accepted_rounds: int
    rejected_rounds: int
    convergence_round: int | None
    initial_validation_score: float
    final_validation_score: float
    published_document_hash: str
    history: tuple[RoundResult, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_name": self.run_name,
            "total_rounds": self.total_rounds,
            "accepted_rounds": self.accepted_rounds,
            "rejected_rounds": self.rejected_rounds,
            "convergence_round": self.convergence_round,
            "initial_validation_score": self.initial_validation_score,
            "final_validation_score": self.final_validation_score,
            "published_document_hash": self.published_document_hash,
            "history": [item.to_dict() for item in self.history],
        }
