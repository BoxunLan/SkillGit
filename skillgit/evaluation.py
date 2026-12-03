"""Task answer extraction and deterministic reference evaluators."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from skillgit.datasets import Task
from skillgit.utils import normalize_text

_ANSWER_TAG = re.compile(r"<answer>(.*?)</answer>", re.IGNORECASE | re.DOTALL)
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


@dataclass(frozen=True, slots=True)
class Evaluation:
    success: bool
    score: float
    answer: str
    feedback: str


class Evaluator(Protocol):
    def evaluate(self, task: Task, response: str) -> Evaluation:
        """Grade one response without changing the task or response."""


def extract_answer(response: str) -> str:
    matches = _ANSWER_TAG.findall(response)
    if matches:
        return matches[-1].strip()
    return response.strip()


def normalize_answer(value: str) -> str:
    normalized = normalize_text(value).casefold()
    normalized = normalized.strip(" \t\r\n.,;:!?\"'`")
    if _NUMBER.fullmatch(normalized):
        number = float(normalized)
        if number.is_integer():
            return str(int(number))
        return format(number, ".15g")
    if re.fullmatch(r"[\[(]?[abcde][\])]?", normalized):
        return normalized.strip("[]()")
    return normalized


class ExactMatchEvaluator:
    """Exact normalized match suitable for the offline demo and simple QA."""

    def evaluate(self, task: Task, response: str) -> Evaluation:
        answer = extract_answer(response)
        success = normalize_answer(answer) == normalize_answer(task.expected)
        feedback = (
            "The answer matched the reference."
            if success
            else "The answer was incorrect. Re-examine the task type and output contract."
        )
        return Evaluation(
            success=success,
            score=1.0 if success else 0.0,
            answer=answer,
            feedback=feedback,
        )
