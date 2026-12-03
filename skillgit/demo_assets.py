"""Self-contained demo data generation for installed packages."""

from __future__ import annotations

import json
from pathlib import Path

from skillgit.config import RunConfig, load_config
from skillgit.datasets import Task
from skillgit.utils import atomic_write_text

_SKILL = """# Arithmetic Execution Skill

## RULE:answer-format
Return the final result inside exactly one `<answer>...</answer>` block. Do not
include explanatory text inside the block.

## RULE:inspection
Read the full task before answering. Apply a named arithmetic procedure when one
is present in this document.
"""

_ADDITION = [
    (1, 2), (3, 5), (4, 9), (7, 8), (11, 6), (12, 7), (15, 3), (20, 14),
    (6, 7), (14, 9), (17, 8), (25, 16),
]
_SUBTRACTION = [
    (9, 4), (12, 5), (18, 7), (21, 8), (30, 9), (40, 17), (55, 26),
    (8, 3), (14, 6), (22, 9), (35, 12), (10, 3), (19, 8), (28, 13), (41, 17),
]
_MULTIPLICATION = [
    (2, 3), (4, 6), (5, 7), (8, 9), (11, 4), (12, 12), (13, 2), (6, 15), (7, 7),
    (3, 4), (7, 8), (9, 6), (15, 3), (4, 5), (6, 9), (12, 5), (14, 7),
]


def _tasks(prefix: str, values: list[tuple[int, int]], operator: str, kind: str) -> list[Task]:
    result: list[Task] = []
    for index, (left, right) in enumerate(values, start=1):
        expected = {
            "+": left + right,
            "-": left - right,
            "*": left * right,
        }[operator]
        private_values = [f"ORG-{prefix.upper()}-{index:02d}-{left:x}{right:x}"]
        result.append(
            Task(
                task_id=f"{prefix}-{index:03d}",
                prompt=f"{left} {operator} {right}",
                expected=str(expected),
                metadata={
                    "type": kind,
                    "private_values": private_values,
                },
            )
        )
    return result


def create_demo_config(output_dir: Path) -> RunConfig:
    """Create a complete synthetic run and return its strict configuration."""

    root = output_dir.resolve()
    inputs = root / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    atomic_write_text(inputs / "skill.md", _SKILL)

    train = [
        *_tasks("train-a", _ADDITION[:8], "+", "addition"),
        *_tasks("train-s", _SUBTRACTION[:7], "-", "subtraction"),
        *_tasks("train-m", _MULTIPLICATION[:9], "*", "multiplication"),
    ]
    validation = [
        *_tasks("val-a", _ADDITION[8:], "+", "addition"),
        *_tasks("val-s", _SUBTRACTION[7:11], "-", "subtraction"),
        *_tasks("val-m", _MULTIPLICATION[9:13], "*", "multiplication"),
    ]
    test = [
        *_tasks("test-a", [(6, 7), (14, 9), (17, 8), (25, 16)], "+", "addition"),
        *_tasks("test-s", [(10, 3), (19, 8), (28, 13), (41, 17)], "-", "subtraction"),
        *_tasks("test-m", [(4, 5), (6, 9), (12, 5), (14, 7)], "*", "multiplication"),
    ]
    for filename, values in (
        ("train.jsonl", train),
        ("validation.jsonl", validation),
        ("test.jsonl", test),
    ):
        text = "\n".join(
            json.dumps(task.to_dict(), ensure_ascii=False, sort_keys=True)
            for task in values
        ) + "\n"
        atomic_write_text(inputs / filename, text)

    config_text = """[run]
name = "synthetic-demo"
seed = 7
output_dir = "."

[data]
train = "inputs/train.jsonl"
validation = "inputs/validation.jsonl"
test = "inputs/test.jsonl"
initial_skill = "inputs/skill.md"
num_clients = 3
partition_key = "type"

[protocol]
max_rounds = 4
stop_after_consecutive_rejections = 2
participation_rate = 0.67
edit_budget_start = 4
edit_budget_end = 2
max_document_tokens = 4000
max_experience_entries = 120
privacy_max_attempts = 2
validation_tolerance = 0.000000000001
train_items_per_round = 6

[backend]
kind = "demo"
model = "deterministic-demo"
privacy_mode = "literal"
"""
    config_path = root / "demo.toml"
    atomic_write_text(config_path, config_text)
    return load_config(config_path)
