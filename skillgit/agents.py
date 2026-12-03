"""Executor, optimizer, sanitizer, and auditor role implementations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from skillgit.backends.base import ChatMessage, ModelBackend
from skillgit.datasets import Task
from skillgit.errors import ModelError, ProtocolError
from skillgit.privacy import AuditResult
from skillgit.prompts import render_prompt
from skillgit.protocol import (
    Commit,
    Edit,
    ExecutionEvidence,
    GlobalExperience,
    LocalExperience,
    build_edit,
)
from skillgit.skill import SkillDocument
from skillgit.utils import parse_json_object


@dataclass(frozen=True, slots=True)
class Execution:
    task_id: str
    prompt: str
    response: str


@dataclass(frozen=True, slots=True)
class CommitProposal:
    edits: tuple[Edit, ...]
    experience: LocalExperience


class Executor(Protocol):
    def execute(self, document: SkillDocument, task: Task) -> Execution:
        """Execute one task using only the current skill."""


class Optimizer(Protocol):
    def propose(
        self,
        document: SkillDocument,
        experience: GlobalExperience,
        evidence: list[ExecutionEvidence] | tuple[ExecutionEvidence, ...],
        *,
        edit_budget: int,
        max_document_tokens: int,
        round_index: int,
    ) -> CommitProposal:
        """Propose bounded edits from scored local trajectories."""


class ModelExecutor:
    def __init__(
        self,
        backend: ModelBackend,
        *,
        dataset_name: str = "task dataset",
        answer_format: str = "exactly one <answer>...</answer> block",
        max_turns: int = 1,
    ) -> None:
        self.backend = backend
        self.dataset_name = dataset_name
        self.answer_format = answer_format
        self.max_turns = max_turns

    def execute(self, document: SkillDocument, task: Task) -> Execution:
        prompt = render_prompt(
            "executor",
            dataset=self.dataset_name,
            skill_document=document.text,
            task_instance=task.prompt,
            answer_format=self.answer_format,
            max_turns=str(self.max_turns),
        )
        response = self.backend.complete([ChatMessage(role="user", content=prompt)], role="executor")
        return Execution(task_id=task.task_id, prompt=task.prompt, response=response)


def _parse_edits(value: object, *, edit_budget: int) -> tuple[Edit, ...]:
    if not isinstance(value, list):
        raise ModelError("optimizer field 'edits' must be an array")
    if len(value) > edit_budget:
        raise ModelError(f"optimizer proposed {len(value)} edits, exceeding budget {edit_budget}")
    edits: list[Edit] = []
    for raw in value:
        if not isinstance(raw, dict):
            raise ModelError("each edit must be an object")
        try:
            edit = build_edit(
                operation=str(raw["operation"]),
                target=str(raw["target"]),
                content=str(raw["content"]),
                evidence=[str(item) for item in raw.get("evidence", [])],
            )
        except (KeyError, TypeError, ProtocolError) as exc:
            raise ModelError(f"invalid optimizer edit: {exc}") from exc
        edits.append(edit)
    if len({edit.edit_id for edit in edits}) != len(edits):
        raise ModelError("optimizer returned duplicate edit ids")
    return tuple(edits)


def parse_commit_proposal(text: str, *, edit_budget: int) -> CommitProposal:
    value = parse_json_object(text)
    edits = _parse_edits(value.get("edits", []), edit_budget=edit_budget)
    experience_value = value.get("experience")
    if not isinstance(experience_value, dict):
        raise ModelError("optimizer field 'experience' must be an object")
    try:
        experience = LocalExperience.from_dict(experience_value)
    except ProtocolError as exc:
        raise ModelError(str(exc)) from exc
    return CommitProposal(edits=edits, experience=experience)


class ModelOptimizer:
    def __init__(self, backend: ModelBackend) -> None:
        self.backend = backend

    def propose(
        self,
        document: SkillDocument,
        experience: GlobalExperience,
        evidence: list[ExecutionEvidence] | tuple[ExecutionEvidence, ...],
        *,
        edit_budget: int,
        max_document_tokens: int,
        round_index: int,
    ) -> CommitProposal:
        trajectories = "\n\n".join(item.for_optimizer() for item in evidence)
        prompt = render_prompt(
            "optimizer",
            current_document=document.text,
            trajectories=trajectories,
            global_experience=experience.render(),
            edit_budget=str(edit_budget),
            size_ceiling=str(max_document_tokens),
        )
        response = self.backend.complete([ChatMessage(role="user", content=prompt)], role="optimizer")
        return parse_commit_proposal(response, edit_budget=edit_budget)


class ModelCommitSanitizer:
    def __init__(self, backend: ModelBackend) -> None:
        self.backend = backend

    def sanitize(self, commit: Commit) -> Commit:
        payload = {
            "edits": [
                {
                    "edit_id": edit.edit_id,
                    "operation": edit.operation.value,
                    "target": edit.target,
                    "content": edit.content,
                    "evidence": list(edit.evidence),
                }
                for edit in commit.edits
            ],
            "experience": commit.experience.to_dict(),
        }
        prompt = render_prompt(
            "sanitizer",
            commit_payload=json.dumps(payload, ensure_ascii=False, indent=2),
        )
        response = self.backend.complete([ChatMessage(role="user", content=prompt)], role="sanitizer")
        value = parse_json_object(response)
        raw_edits = value.get("edits")
        experience_value = value.get("experience")
        if not isinstance(raw_edits, list) or not isinstance(experience_value, dict):
            raise ModelError("sanitizer must return edits and experience")
        if len(raw_edits) != len(commit.edits):
            raise ModelError("sanitizer changed the number of edits")
        sanitized_edits: list[Edit] = []
        for original, raw in zip(commit.edits, raw_edits, strict=True):
            if not isinstance(raw, dict):
                raise ModelError("sanitizer edit must be an object")
            if (
                str(raw.get("edit_id")) != original.edit_id
                or str(raw.get("operation")) != original.operation.value
                or str(raw.get("target")) != original.target
            ):
                raise ModelError("sanitizer changed immutable edit structure")
            sanitized_edits.append(
                Edit(
                    edit_id=original.edit_id,
                    operation=original.operation,
                    target=original.target,
                    content=str(raw.get("content", "")),
                    evidence=tuple(str(item) for item in raw.get("evidence", [])),
                )
            )
        experience = LocalExperience.from_dict(experience_value)
        return Commit.create(
            parent_hash=commit.parent_hash,
            client_id=commit.client_id,
            dataset_hash=commit.dataset_hash,
            round_index=commit.round_index,
            edits=sanitized_edits,
            experience=experience,
        )


class ModelPrivacyAuditor:
    def __init__(self, backend: ModelBackend) -> None:
        self.backend = backend

    def audit(self, commit: Commit, private_values: tuple[str, ...]) -> AuditResult:
        prompt = render_prompt(
            "privacy-audit",
            commit_payload=commit.canonical_payload(),
            private_value_set=json.dumps(private_values, ensure_ascii=False),
        )
        response = self.backend.complete([ChatMessage(role="user", content=prompt)], role="auditor")
        value = parse_json_object(response)
        passed = value.get("pass")
        if not isinstance(passed, bool):
            raise ModelError("auditor response must contain a boolean 'pass' field")
        evidence = value.get("evidence", [])
        if not isinstance(evidence, list):
            raise ModelError("auditor 'evidence' field must be an array")
        return AuditResult(passed=passed, evidence=tuple(str(item) for item in evidence))


class ModelPrivateValueExtractor:
    """Optional local extractor; its output never leaves the client as raw data."""

    def __init__(self, backend: ModelBackend) -> None:
        self.backend = backend

    def extract(self, data_sample: str) -> tuple[str, ...]:
        prompt = render_prompt("private-values", data_sample=data_sample)
        response = self.backend.complete(
            [ChatMessage(role="user", content=prompt)],
            role="privacy-extractor",
        )
        value = parse_json_object(response)
        result: set[str] = set()
        for key in ("path", "identifier", "other"):
            items = value.get(key, [])
            if not isinstance(items, list):
                raise ModelError(f"private-value field {key!r} must be an array")
            result.update(str(item).strip() for item in items if str(item).strip())
        return tuple(sorted(result))
