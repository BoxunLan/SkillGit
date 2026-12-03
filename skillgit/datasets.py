"""JSONL task loading and deterministic controlled non-IID partitioning."""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skillgit.errors import ConfigurationError, ProtocolError
from skillgit.utils import canonical_json, normalize_text, sha256_value

_PRIVATE_LITERAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{5,}")
_ALLOWED_TASK_KEYS = {"id", "prompt", "expected", "metadata"}


@dataclass(frozen=True, slots=True)
class Task:
    task_id: str
    prompt: str
    expected: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.task_id.strip():
            raise ProtocolError("task id must not be empty")
        if not self.prompt.strip():
            raise ProtocolError(f"task {self.task_id} has an empty prompt")
        if not self.expected.strip():
            raise ProtocolError(f"task {self.task_id} has an empty expected answer")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.task_id,
            "prompt": self.prompt,
            "expected": self.expected,
            "metadata": self.metadata,
        }


def load_jsonl_tasks(path: Path, *, split: str) -> list[Task]:
    if not path.exists():
        raise ConfigurationError(f"{split} split does not exist: {path}")
    tasks: list[Task] = []
    seen: set[str] = set()
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ConfigurationError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(value, dict):
                raise ConfigurationError(f"{path}:{line_number}: task must be a JSON object")
            unknown = set(value) - _ALLOWED_TASK_KEYS
            if unknown:
                raise ConfigurationError(
                    f"{path}:{line_number}: unknown task key(s): {', '.join(sorted(unknown))}"
                )
            metadata = value.get("metadata", {})
            if not isinstance(metadata, dict):
                raise ConfigurationError(f"{path}:{line_number}: metadata must be an object")
            try:
                task = Task(
                    task_id=str(value["id"]),
                    prompt=str(value["prompt"]),
                    expected=str(value["expected"]),
                    metadata=metadata,
                )
            except (KeyError, ProtocolError) as exc:
                raise ConfigurationError(f"{path}:{line_number}: {exc}") from exc
            if task.task_id in seen:
                raise ConfigurationError(f"{path}:{line_number}: duplicate task id {task.task_id!r}")
            seen.add(task.task_id)
            tasks.append(task)
    if not tasks:
        raise ConfigurationError(f"{split} split is empty: {path}")
    return tasks


def load_and_validate_splits(
    train_path: Path,
    validation_path: Path,
    test_path: Path,
) -> tuple[list[Task], list[Task], list[Task]]:
    train = load_jsonl_tasks(train_path, split="train")
    validation = load_jsonl_tasks(validation_path, split="validation")
    test = load_jsonl_tasks(test_path, split="test")
    split_ids = {
        "train": {task.task_id for task in train},
        "validation": {task.task_id for task in validation},
        "test": {task.task_id for task in test},
    }
    for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
        overlap = split_ids[left] & split_ids[right]
        if overlap:
            sample = ", ".join(sorted(overlap)[:5])
            raise ConfigurationError(f"{left}/{right} task ids overlap: {sample}")
    return train, validation, test


def dataset_hash(tasks: list[Task] | tuple[Task, ...]) -> str:
    return sha256_value([task.to_dict() for task in tasks])


def _group_key(task: Task, partition_key: str) -> str:
    value = task.metadata.get(partition_key, "default")
    return normalize_text(str(value)) or "default"


def _allocate(total: int, weights: list[float]) -> list[int]:
    raw = [total * weight / sum(weights) for weight in weights]
    counts = [int(value) for value in raw]
    remainder = total - sum(counts)
    ranked = sorted(
        range(len(weights)),
        key=lambda index: (raw[index] - counts[index], weights[index]),
        reverse=True,
    )
    for index in ranked[:remainder]:
        counts[index] += 1
    return counts


def partition_non_iid(
    tasks: list[Task],
    *,
    num_clients: int,
    seed: int,
    partition_key: str = "type",
) -> list[list[Task]]:
    """Partition one split into deterministic controlled non-IID client slices.

    Each label/type is mixed with a seeded client weighting, so client label
    proportions differ while every task is assigned exactly once.
    """

    if num_clients < 1:
        raise ConfigurationError("num_clients must be positive")
    if len(tasks) < num_clients:
        raise ConfigurationError("each client needs at least one task in the split")
    rng = random.Random(seed)
    grouped: dict[str, list[Task]] = {}
    for task in tasks:
        grouped.setdefault(_group_key(task, partition_key), []).append(task)
    clients: list[list[Task]] = [[] for _ in range(num_clients)]
    for group_name in sorted(grouped):
        group = sorted(grouped[group_name], key=lambda item: item.task_id)
        rng.shuffle(group)
        weights = [rng.uniform(0.25, 1.75) for _ in range(num_clients)]
        counts = _allocate(len(group), weights)
        cursor = 0
        for client_index, count in enumerate(counts):
            clients[client_index].extend(group[cursor : cursor + count])
            cursor += count
    for client in clients:
        if not client:
            raise ConfigurationError(
                "controlled non-IID partition produced an empty client; provide more tasks"
            )
        rng.shuffle(client)
    return clients


def private_values_for(tasks: list[Task] | tuple[Task, ...]) -> tuple[str, ...]:
    """Collect explicitly declared private literals from local task metadata.

    Production deployments can replace this with an LLM extractor. The
    dependency-free default never invents values from the task prompt.
    """

    values: set[str] = set()
    for task in tasks:
        declared = task.metadata.get("private_values", [])
        if isinstance(declared, str):
            declared = [declared]
        if isinstance(declared, list):
            values.update(str(item) for item in declared if str(item).strip())
    return tuple(sorted(values))


def deterministic_private_values(tasks: list[Task] | tuple[Task, ...]) -> tuple[str, ...]:
    """Best-effort local literals for the offline demo only.

    This extractor is intentionally not advertised as a semantic privacy
    solution. It scans metadata fields and returns only literal-looking values.
    """

    declared = set(private_values_for(tasks))
    for task in tasks:
        for key, value in task.metadata.items():
            if "private" not in key.casefold():
                continue
            for candidate in _PRIVATE_LITERAL.findall(canonical_json(value)):
                if len(candidate) >= 8:
                    declared.add(candidate.strip('"'))
    return tuple(sorted(item for item in declared if item))
